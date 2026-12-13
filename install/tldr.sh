#!/usr/bin/env bash
# 安装 tldr 命令行帮助（tealdeer 客户端，GitHub Release 固定版本 + sha256 校验）到 ~/.local/bin/tldr
# 选 tealdeer：单二进制、离线缓存、--raw 输出原始 markdown 可供脚本消费
# 升级前用 tools/latest-version.sh tldr 查上游
# 用法: ./install/tldr.sh [--remove] [--update]；CN=1 走国内代理
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="${HOME}/.local/bin"
TLDR_BIN="${BIN_DIR}/tldr"
TLDR_VERSION="1.9.1"
CURL_USER_AGENT="configs-install-tldr"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"
PAGES_SOURCE="${SCRIPT_DIR}/../configs/tldr/pages"
PAGES_DEST="${HOME}/.local/share/tealdeer/pages"

UPDATE=0
REMOVE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --remove) REMOVE=1 ;;
        --update) UPDATE=1 ;;
        *) echo "未知参数: $1" >&2; exit 1 ;;
    esac
    shift
done

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "tldr（tealdeer）" || exit 0
    remove_file "$TLDR_BIN"
    while IFS= read -r rel; do
        remove_file "$PAGES_DEST/$rel"
    done < <(cd "$PAGES_SOURCE" && find . -type f | sed 's|^\./||')
    exit 0
fi

# 自定义页逐文件覆盖仓库托管的页，目标目录里用户自己的页不动；
# 清单走 fd 3，stdin 留给 write_file_if_changed 的更新确认
if [[ -d "$PAGES_SOURCE" ]]; then
    mkdir -p "$PAGES_DEST"
    while IFS= read -r -u 3 rel; do
        tmp="$(mktemp)"
        cp "$PAGES_SOURCE/$rel" "$tmp"
        write_file_if_changed "$PAGES_DEST/$rel" "$tmp"
        rm -f "$tmp"
    done 3< <(cd "$PAGES_SOURCE" && find . -type f | sed 's|^\./||')
fi

for dep in curl install mktemp uname; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep" >&2
        exit 1
    fi
done
require_sha256

local_version=""
if [[ -x "$TLDR_BIN" ]]; then
    local_version="$("$TLDR_BIN" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
fi

if [[ -z "$local_version" ]]; then
    if [[ "$UPDATE" == "1" ]]; then
        echo "未安装，跳过: $TLDR_BIN"
        exit 0
    fi
    echo "tldr 未安装，将安装 tealdeer ${TLDR_VERSION}"
elif [[ "$local_version" == "$TLDR_VERSION" ]]; then
    echo "tldr (tealdeer) ${TLDR_VERSION} 已安装: $TLDR_BIN"
    exit 0
else
    confirm_update "tldr: ${local_version} -> tealdeer ${TLDR_VERSION}" || exit 0
fi

os=$(uname -s)
arch=$(uname -m)
case "$os/$arch" in
    Darwin/x86_64) target="macos-x86_64" ;;
    Darwin/arm64) target="macos-aarch64" ;;
    Linux/x86_64) target="linux-x86_64-musl" ;;
    Linux/aarch64 | Linux/arm64) target="linux-aarch64-musl" ;;
    *) echo "错误: 不支持的平台 ${os}/${arch}" >&2; exit 1 ;;
esac

tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT
asset="tealdeer-${target}"
base_url="https://github.com/tealdeer-rs/tealdeer/releases/download/v${TLDR_VERSION}"
if [[ "${CN:-}" == "1" ]]; then
    base_url="${GITHUB_RELEASE_PROXY}${base_url}"
fi

curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "$base_url/$asset" -o "$tmp_dir/$asset"
curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "$base_url/$asset.sha256" -o "$tmp_dir/$asset.sha256"
expected="$(awk 'NR == 1 { print $1 }' "$tmp_dir/$asset.sha256")"
verify_sha256 "$tmp_dir/$asset" "$expected"

mkdir -p "$BIN_DIR"
install -m 755 "$tmp_dir/$asset" "$TLDR_BIN"

echo "tldr (tealdeer) 安装完成: $TLDR_BIN"
echo "首次使用自动拉取 tldr-pages 缓存；tldr --raw <cmd> 输出原始 markdown"
"$TLDR_BIN" --version
