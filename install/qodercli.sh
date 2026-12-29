#!/bin/bash
# 安装/更新 qodercli（国际版）：调用官方安装脚本，本脚本只做版本检查与卸载 wrapper
# 固定版本写在 QODERCLI_VERSION；升级前用 tools/latest-version.sh qodercli 查上游

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"

BIN_DIR="${HOME}/.local/bin"
QODERCLI_BIN="${BIN_DIR}/qodercli"
QODERCLI_VERSION="1.2.7"
OFFICIAL_INSTALL_URL="https://qoder.com/install"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 qodercli（国际版）
  --update  更新已安装的工具（未安装则跳过）

通过官方安装脚本 ${OFFICIAL_INSTALL_URL} 安装国际版 qodercli。
EOF
}

UPDATE=0
REMOVE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --remove)
            REMOVE=1
            ;;
        --update)
            UPDATE=1
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            usage
            exit 1
            ;;
    esac
    shift
done

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "qodercli（国际版）" || exit 0
    remove_file "$QODERCLI_BIN"
    for path in "${HOME}/.qoder/bin/qodercli" "${HOME}/.qoder/entry"; do
        if [[ -d "$path" ]]; then
            remove_dir "$path"
        else
            remove_file "$path"
        fi
    done
    exit 0
fi

for dep in curl bash mktemp grep head; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep" >&2
        exit 1
    fi
done

local_version=""
if [[ -x "$QODERCLI_BIN" ]]; then
    local_version="$("$QODERCLI_BIN" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
fi

if [[ "$UPDATE" == "1" && ! -x "$QODERCLI_BIN" ]]; then
    echo "未安装，跳过: qodercli"
    exit 0
fi

if [[ "$local_version" == "$QODERCLI_VERSION" ]]; then
    echo "qodercli ${QODERCLI_VERSION} 已安装: $QODERCLI_BIN"
    exit 0
fi

if [[ -n "$local_version" ]]; then
    echo "当前 qodercli: ${local_version} (${QODERCLI_BIN})"
    echo "目标 qodercli: ${QODERCLI_VERSION}"
    confirm_update "qodercli: ${local_version} -> ${QODERCLI_VERSION}" || exit 0
else
    echo "qodercli 未安装，将安装目标版本 ${QODERCLI_VERSION}"
fi

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
installer="${tmp_dir}/install.sh"

echo "下载官方安装脚本: ${OFFICIAL_INSTALL_URL}"
curl -fsSL "$OFFICIAL_INSTALL_URL" -o "$installer"
echo "使用官方安装脚本安装 qodercli v${QODERCLI_VERSION}..."
bash "$installer" --version "v${QODERCLI_VERSION}"

echo ""
echo "qodercli 安装完成: $QODERCLI_BIN"
"$QODERCLI_BIN" --version
