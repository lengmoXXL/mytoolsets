#!/usr/bin/env bash
# 安装鼠须管 Squirrel（Rime 的 macOS 发行版，固定版本 pkg）+ 极简配置
# 配置：朙月拼音（默认简体）+「命令」方案（lua 按命令名推荐参数组合并解释）
# 用法: ./install/rime.sh [--remove] [--update]
#   --update  未安装则跳过；版本或配置不一致时确认后更新
#   --remove  卸载 Squirrel 与本脚本部署的配置（保留用户词库）
#   CN=1      走国内代理下载 GitHub Release
# 安装后需在 系统设置 → 键盘 → 输入法 添加「鼠须管」（在中文分类下）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../tools/common.sh"

# 查上游最新版本: tools/latest-version.sh squirrel
SQUIRREL_VERSION="1.1.2"
PKG_URL="https://github.com/rime/squirrel/releases/download/${SQUIRREL_VERSION}/Squirrel-${SQUIRREL_VERSION}.pkg"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"
APP="/Library/Input Methods/Squirrel.app"
RIME_DIR="$HOME/Library/Rime"
CONFIG_SOURCE="$SCRIPT_DIR/../configs/rime"

# 逐文件托管的配置相对路径；lua/ 整目录托管，不在其中
managed_files() {
    local f rel
    while IFS= read -r f; do
        rel="${f#"$CONFIG_SOURCE"/}"
        [[ "$rel" == lua/* ]] && continue
        echo "$rel"
    done < <(find "$CONFIG_SOURCE" -type f)
}

REMOVE=0
UPDATE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --remove) REMOVE=1; shift ;;
        --update) UPDATE=1; shift ;;
        *) echo "未知参数: $1" >&2; exit 1 ;;
    esac
done

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "鼠须管 Squirrel（应用 + 部署的配置，保留用户词库）" || exit 0
    if [[ -d "$APP" ]]; then
        sudo rm -rf "$APP"
        echo "已删除: $APP"
    fi
    while IFS= read -r rel; do
        remove_file "$RIME_DIR/$rel"
    done < <(managed_files)
    remove_dir "$RIME_DIR/lua"
    echo "提示: 请在 系统设置 → 键盘 → 输入法 中移除鼠须管"
    exit 0
fi

if [[ "$UPDATE" == "1" && ! -d "$APP" ]]; then
    echo "未安装，跳过: $APP"
    exit 0
fi

install_app=1
if [[ -d "$APP" ]]; then
    current="$(defaults read "$APP/Contents/Info" CFBundleVersion 2>/dev/null || echo unknown)"
    if [[ "$current" == "$SQUIRREL_VERSION" ]]; then
        echo "鼠须管已是 ${SQUIRREL_VERSION}，跳过安装"
        install_app=0
    elif ! confirm_update "鼠须管 ${current} -> ${SQUIRREL_VERSION}"; then
        install_app=0
    fi
fi

if [[ "$install_app" == "1" ]]; then
    url="$PKG_URL"
    if [[ "${CN:-}" == "1" ]]; then
        url="${GITHUB_RELEASE_PROXY}${url}"
    fi
    pkg_dir="$(mktemp -d)"
    echo "下载 Squirrel ${SQUIRREL_VERSION}..."
    curl -fL "$url" -o "$pkg_dir/Squirrel.pkg"
    sudo installer -pkg "$pkg_dir/Squirrel.pkg" -target /
    rm -rf "$pkg_dir"
fi

# 用户目录含词库等运行时数据，只逐文件覆盖本脚本管理的配置；lua/ 整目录托管
while IFS= read -r rel; do
    tmp="$(mktemp)"
    cp "$CONFIG_SOURCE/$rel" "$tmp"
    write_file_if_changed "$RIME_DIR/$rel" "$tmp"
done < <(managed_files)

mkdir -p "$RIME_DIR/lua"
lua_changes="$(rsync -nai --delete "$CONFIG_SOURCE/lua/" "$RIME_DIR/lua/")"
if [[ -n "$lua_changes" ]]; then
    echo "$lua_changes"
    if [[ "$UPDATE" != "1" ]] || confirm_update "rime lua"; then
        rsync -ai --delete "$CONFIG_SOURCE/lua/" "$RIME_DIR/lua/"
        echo "rime lua 已更新"
    fi
fi

if [[ -x "$APP/Contents/MacOS/Squirrel" ]]; then
    "$APP/Contents/MacOS/Squirrel" --reload || true
fi

echo ""
echo "配置已部署: $RIME_DIR"
echo "首次使用: 系统设置 → 键盘 → 输入法 添加「鼠须管」（中文分类下）"
echo "F4 切换方案: 朙月拼音（简体）/ 命令（打命令名出参数候选，回车上屏原文）"
echo "重新部署: Ctrl+Option+\` 或 $APP/Contents/MacOS/Squirrel --reload"
