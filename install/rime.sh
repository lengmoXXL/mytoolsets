#!/usr/bin/env bash
# 安装鼠须管 Squirrel（Rime 的 macOS 发行版，固定版本 pkg）+ 雾凇拼音 rime-ice + 极简配置
# 配置：雾凇拼音 +「命令」方案（lua 按词库做 Tab 补全：下拉提示下一个 token 和注释，参数位置提示占位符）
# 用法: ./install/rime.sh [--remove] [--update]
#   --update  未安装则跳过；版本、内容或配置不一致时确认后更新
#   --remove  卸载 Squirrel、雾凇拼音与本脚本部署的配置（保留用户词库）
#   CN=1      走国内代理下载 GitHub Release
# 安装后需在 系统设置 → 键盘 → 输入法 添加「鼠须管」（在中文分类下）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../tools/common.sh"

# 查上游最新版本: tools/latest-version.sh squirrel
SQUIRREL_VERSION="1.1.2"
PKG_URL="https://github.com/rime/squirrel/releases/download/${SQUIRREL_VERSION}/Squirrel-${SQUIRREL_VERSION}.pkg"
# 上游只有滚动 nightly，没有版本号，用 full.zip 的 SHA256 固定内容
# 查上游最新内容: tools/latest-version.sh rime-ice
RIME_ICE_SHA256="537dd32713993a0170ae15f99009c6d36776a1185d46eaa94e59fc2e8f541156"
RIME_ICE_URL="https://github.com/iDvel/rime-ice/releases/latest/download/full.zip"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"
APP="/Library/Input Methods/Squirrel.app"
RIME_DIR="$HOME/Library/Rime"
CONFIG_SOURCE="$SCRIPT_DIR/../configs/rime"
STATE_DIR="$HOME/.local/share/configs-setup"
VERSIONS_DIR="$STATE_DIR/versions"
RIME_ICE_MARKER="$VERSIONS_DIR/rime-ice"
RIME_ICE_MANIFEST="$STATE_DIR/rime-ice-files"

list_files() {
    (cd "$1" && find . -type f | sed 's|^\./||' | sort)
}

# 删除已部署文件所在的上级空目录，不删 RIME_DIR 本身
prune_empty_dirs() {
    local dir="${1%/*}"
    while [[ "$dir" == "$RIME_DIR"/* ]]; do
        rmdir "$dir" 2>/dev/null || break
        dir="${dir%/*}"
    done
}

remove_deployed() {
    remove_file "$RIME_DIR/$1"
    prune_empty_dirs "$RIME_DIR/$1"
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
    confirm_remove "鼠须管 Squirrel（应用 + 雾凇拼音 + 部署的配置，保留用户词库）" || exit 0
    if [[ -d "$APP" ]]; then
        sudo rm -rf "$APP"
        echo "已删除: $APP"
    fi
    while IFS= read -r rel; do
        remove_deployed "$rel"
    done < <(list_files "$CONFIG_SOURCE")
    if [[ -f "$RIME_ICE_MANIFEST" ]]; then
        while IFS= read -r rel; do
            remove_deployed "$rel"
        done < "$RIME_ICE_MANIFEST"
    fi
    remove_file "$RIME_ICE_MANIFEST"
    remove_file "$RIME_ICE_MARKER"
    echo "提示: 请在 系统设置 → 键盘 → 输入法 中移除鼠须管"
    exit 0
fi

if [[ "$UPDATE" == "1" && ! -d "$APP" ]]; then
    echo "未安装，跳过: $APP"
    exit 0
fi

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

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
    echo "下载 Squirrel ${SQUIRREL_VERSION}..."
    curl -fL "$url" -o "$tmp_dir/Squirrel.pkg"
    sudo installer -pkg "$tmp_dir/Squirrel.pkg" -target /
fi

install_rime_ice=1
if [[ -f "$RIME_ICE_MANIFEST" ]]; then
    current="$(cat "$RIME_ICE_MARKER" 2>/dev/null || echo unknown)"
    if [[ "$current" == "$RIME_ICE_SHA256" ]]; then
        echo "雾凇拼音已是 ${RIME_ICE_SHA256:0:12}，跳过安装"
        install_rime_ice=0
    elif ! confirm_update "雾凇拼音 rime-ice ${current:0:12} -> ${RIME_ICE_SHA256:0:12}"; then
        install_rime_ice=0
    fi
fi

if [[ "$install_rime_ice" == "1" ]]; then
    require_sha256
    url="$RIME_ICE_URL"
    if [[ "${CN:-}" == "1" ]]; then
        url="${GITHUB_RELEASE_PROXY}${url}"
    fi
    echo "下载雾凇拼音 full.zip ..."
    curl -fL "$url" -o "$tmp_dir/full.zip"
    verify_sha256 "$tmp_dir/full.zip" "$RIME_ICE_SHA256"
    unzip -q "$tmp_dir/full.zip" -d "$tmp_dir/full"

    new_manifest="$tmp_dir/manifest"
    list_files "$tmp_dir/full" > "$new_manifest"

    # 删除只按上一版清单做：上一版有、新包没有的文件
    if [[ -f "$RIME_ICE_MANIFEST" ]]; then
        while IFS= read -r rel; do
            if ! grep -qxF "$rel" "$new_manifest"; then
                remove_deployed "$rel"
            fi
        done < "$RIME_ICE_MANIFEST"
    fi

    # 不加 --delete：lua/ 下用户自己的脚本与包内脚本共存
    rsync -ai "$tmp_dir/full/" "$RIME_DIR/"

    mkdir -p "$VERSIONS_DIR"
    cp "$new_manifest" "$RIME_ICE_MANIFEST"
    echo "$RIME_ICE_SHA256" > "$RIME_ICE_MARKER"
    echo "雾凇拼音已部署: ${RIME_ICE_SHA256:0:12}"
fi

# 用户目录含词库等运行时数据，只逐文件覆盖本脚本管理的配置
# 清单走 fd 3，stdin 留给 write_file_if_changed 的更新确认
while IFS= read -r -u 3 rel; do
    tmp="$(mktemp)"
    cp "$CONFIG_SOURCE/$rel" "$tmp"
    write_file_if_changed "$RIME_DIR/$rel" "$tmp"
done 3< <(list_files "$CONFIG_SOURCE")

if [[ -x "$APP/Contents/MacOS/Squirrel" ]]; then
    "$APP/Contents/MacOS/Squirrel" --reload || true
fi

echo ""
echo "配置已部署: $RIME_DIR"
echo "首次使用: 系统设置 → 键盘 → 输入法 添加「鼠须管」（中文分类下）"
echo "F4 切换方案: 雾凇拼音 / 命令（Tab 循环补全下一个 token，回车上屏当前输入）"
echo "重新部署: Ctrl+Option+\` 或 $APP/Contents/MacOS/Squirrel --reload"
