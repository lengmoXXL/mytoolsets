#!/usr/bin/env bash
# 同步某个 App 的 TCC 授权：App 更新（cdhash 变化）时先清掉旧记录，
# 否则保留已有授权；然后逐项检查权限，缺少的就地申请。重复执行可逐步补齐。
#
# 适用于 adhoc 签名的 App（无 TeamIdentifier）：tccd 的记录钉在二进制 cdhash 上，
# App 重建后旧记录会 csreq 失配，而设置面板的开关/`+` 不重写 csreq，必须 tccutil reset。
#
# 用法:
#   tcc-reset.sh                 同步 /Applications/旺财.app 的各项权限
#   tcc-reset.sh --restart       同步后重启 App（会杀掉宿主终端里的会话）
#   tcc-reset.sh --check         只查看当前权限状态
#   tcc-reset.sh /path/App.app   对其它 App 操作

set -uo pipefail

APP="/Applications/旺财.app"
RESTART=0
CHECK=0
for a in "$@"; do
  case "$a" in
    --restart) RESTART=1 ;;
    --check) CHECK=1 ;;
    -*) echo "未知参数: $a" >&2; exit 2 ;;
    *) APP="$a" ;;
  esac
done

INFO="$APP/Contents/Info.plist"
[[ -f "$INFO" ]] || { echo "找不到 $INFO" >&2; exit 1; }
# PlistBuddy 而不是 defaults: defaults 会把中文输出成 \u65fa\u8d22 这样的转义，拿它匹配进程名会失败。
BID=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$INFO") || exit 1
EXEC=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$INFO") || exit 1
PERMISSIONS='ScreenCapture|屏幕录制|Privacy_ScreenCapture
Accessibility|辅助功能|Privacy_Accessibility
PostEvent|键盘鼠标控制|Privacy_Accessibility
SystemPolicyAllFiles|完全磁盘访问|Privacy_AllFiles
SystemPolicyDesktopFolder|桌面文件夹|Privacy_FilesAndFolders'
STATE_FILE="${HOME}/.local/share/tcc-reset/${BID}.cdhash"

CDHASH=$(codesign -dv --verbose=4 "$APP" 2>&1 | sed -n 's/^CDHash=//p' | head -1)
if [[ -z "$CDHASH" ]]; then
  CDHASH=$(shasum -a 256 "$INFO" "$APP/Contents/MacOS/$EXEC" 2>/dev/null | shasum -a 256 | awk '{print $1}')
fi
[[ -n "$CDHASH" ]] || { echo "无法计算 App 指纹: $APP" >&2; exit 1; }

app_running_old_binary() {
  local pid started started_epoch mtime
  pid=$(pgrep -x "$EXEC" | head -1)
  [[ -n "$pid" ]] || return 1
  started=$(LC_ALL=C ps -o lstart= -p "$pid" | awk '{print $1,$2,$3,$4,$5}') || return 1
  started_epoch=$(LC_ALL=C date -j -f '%a %b %d %T %Y' "$started" '+%s' 2>/dev/null) || return 1
  mtime=$(stat -f %m "$APP/Contents/MacOS/$EXEC") || return 1
  (( started_epoch < mtime ))
}

# mode=check 只探测已有授权；mode=sync 在缺少授权时一并触发系统申请。
# 完全磁盘访问与桌面文件夹没有预检 API，访问受保护路径本身就是检查/申请。
permission() {
  python3 - "$1" "$2" <<'PY'
import ctypes
import os
import subprocess
import sys

mode, service = sys.argv[1], sys.argv[2]

if service in ("ScreenCapture", "PostEvent"):
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    preflight = getattr(cg, "CGPreflight" + service + "Access")
    preflight.restype = ctypes.c_bool
    ok = bool(preflight())
    if not ok and mode == "sync":
        request = getattr(cg, "CGRequest" + service + "Access")
        request.restype = ctypes.c_bool
        request()
        ok = bool(preflight())
    sys.exit(0 if ok else 1)

if service == "Accessibility":
    appsvc = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    appsvc.AXIsProcessTrusted.restype = ctypes.c_bool
    ok = bool(appsvc.AXIsProcessTrusted())
    if not ok and mode == "sync":
        subprocess.run([
            "osascript", "-l", "JavaScript", "-e",
            'ObjC.import("ApplicationServices"); $.AXIsProcessTrustedWithOptions($.NSDictionary.dictionaryWithObjectForKey($.NSNumber.numberWithBool(true), $("AXTrustedCheckOptionPrompt")))',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ok = bool(appsvc.AXIsProcessTrusted())
    sys.exit(0 if ok else 1)

if service == "SystemPolicyAllFiles":
    try:
        with open(os.path.expanduser("~/Library/Application Support/com.apple.TCC/TCC.db"), "rb") as f:
            f.read(1)
        sys.exit(0)
    except OSError:
        sys.exit(1)

if service == "SystemPolicyDesktopFolder":
    try:
        os.listdir(os.path.expanduser("~/Desktop"))
        sys.exit(0)
    except OSError:
        sys.exit(1)

sys.exit(2)
PY
}

PANES=""
add_pane() {
  case " $PANES " in
    *" $1 "*) ;;
    *) PANES="${PANES}${PANES:+ }$1" ;;
  esac
}

ensure_permission() {
  local service="$1" label="$2" pane="$3" mode="sync"
  if (( CHECK )); then
    mode="check"
  fi
  if permission "$mode" "$service"; then
    echo "$label: OK"
    return
  fi
  if (( CHECK )); then
    echo "$label: 缺少"
  else
    echo "$label: 待授权"
    add_pane "$pane"
  fi
}

echo "目标: $APP ($BID)"
if (( CHECK )); then
  if [[ -f "$STATE_FILE" && "$(cat "$STATE_FILE" 2>/dev/null)" == "$CDHASH" ]]; then
    echo "App 指纹: 未更新"
  else
    echo "App 指纹: 已更新或首次运行"
  fi
else
  if app_running_old_binary; then
    echo "App 正在运行旧版本，请完全退出并重新打开后再运行本脚本，否则授权会绑定到旧二进制。"
    exit 1
  fi
  if [[ -f "$STATE_FILE" && "$(cat "$STATE_FILE" 2>/dev/null)" == "$CDHASH" ]]; then
    echo "App 未更新，保留已有授权"
  else
    echo "App 已更新或首次运行，清除旧 TCC 记录"
    while IFS='|' read -r service _ _; do
      tccutil reset "$service" "$BID" >/dev/null 2>&1 || true
    done <<< "$PERMISSIONS"
    mkdir -p "$(dirname "$STATE_FILE")"
    printf '%s\n' "$CDHASH" > "$STATE_FILE"
  fi
fi

while IFS='|' read -r service label pane; do
  ensure_permission "$service" "$label" "$pane"
done <<< "$PERMISSIONS"

if (( CHECK )); then
  exit 0
fi

for pane in $PANES; do
  open "x-apple.systempreferences:com.apple.preference.security?$pane"
done
if [[ -n "$PANES" ]]; then
  echo "还有权限待授权：在系统设置中打开对应开关，然后重新运行本脚本；已授权的不会丢。"
else
  echo "全部权限已授权。"
fi

if (( RESTART )); then
  echo
  echo "重启 App（当前终端会话会被断开，pi 若挂在该会话的 server 下可存活）..."
  pkill -f "$APP/Contents/MacOS/$EXEC"
  sleep 2
  open "$APP"
  sleep 3
fi
