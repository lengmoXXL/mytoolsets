#!/bin/bash
# 安装/更新 qodercli（npm 固定版本，国际版）到 ~/.local
# 不安装 CN 版 @qodercn-ai/qoderclicn；固定版本写在 QODERCLI_VERSION
# 升级前用 tools/latest-version.sh qodercli 查上游

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"

BIN_DIR="${HOME}/.local/bin"
NPM_PREFIX="${HOME}/.local"
QODERCLI_PACKAGE="@qoder-ai/qodercli"
QODERCLI_VERSION="1.2.6"
QODERCLI_BIN="${BIN_DIR}/qodercli"
QODER_BIN="${BIN_DIR}/qoder"
MIN_NODE_VERSION="20.9.0"
NPM_REGISTRY=""

usage() {
    cat << EOF
用法: $0 [--registry URL] [--remove] [--update]

选项:
  --registry URL  使用指定 npm registry
  --remove        卸载 qodercli（国际版）
  --update        更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     使用 npmmirror npm registry（仍安装国际版包）
EOF
}

UPDATE=0
REMOVE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --registry)
            if [[ $# -lt 2 ]]; then
                usage
                exit 1
            fi
            NPM_REGISTRY="$2"
            shift
            ;;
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
    if command -v npm &>/dev/null; then
        npm uninstall -g --prefix "$NPM_PREFIX" "$QODERCLI_PACKAGE"
    else
        remove_file "$QODERCLI_BIN"
        remove_file "$QODER_BIN"
        remove_dir "$NPM_PREFIX/lib/node_modules/@qoder-ai/qodercli"
    fi
    exit 0
fi

if [[ "${CN:-}" == "1" && -z "$NPM_REGISTRY" ]]; then
    NPM_REGISTRY="https://registry.npmmirror.com"
fi

node_ready() {
    command -v node &>/dev/null &&
        command -v npm &>/dev/null &&
        node -e '
            const [major, minor] = process.versions.node.split(".").map(Number);
            process.exit(major > 20 || (major === 20 && minor >= 9) ? 0 : 1);
        ' &>/dev/null
}

if ! node_ready; then
    echo "错误: qodercli 需要 Node.js ${MIN_NODE_VERSION}+ 和 npm，请先运行 install/compiler/node.sh" >&2
    echo "当前 node: $(node --version 2>/dev/null || echo missing)" >&2
    echo "当前 npm: $(npm --version 2>/dev/null || echo missing)" >&2
    exit 1
fi

for dep in grep head; do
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

mkdir -p "$BIN_DIR"

npm_args=(
    install -g
    --min-release-age=0
    --prefix "$NPM_PREFIX"
    --no-fund
    --no-audit
    --loglevel=error
    --progress=false
)

if [[ -n "$NPM_REGISTRY" ]]; then
    npm_args+=(--registry "$NPM_REGISTRY")
fi

npm_args+=("${QODERCLI_PACKAGE}@${QODERCLI_VERSION}")

echo "安装 qodercli ${QODERCLI_VERSION}..."
npm "${npm_args[@]}"

echo ""
echo "qodercli 安装完成: $QODERCLI_BIN"
"$QODERCLI_BIN" --version
