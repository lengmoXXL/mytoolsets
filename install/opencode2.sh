#!/bin/bash
# 安装/更新 OpenCode v2 到 ~/.local，并同步 configs/opencode2 下的主题与 refine-checker 子代理
# 固定版本写在 OPENCODE_VERSION；升级前用 tools/latest-version.sh opencode 查上游
# 不加 --ignore-scripts：包里的 postinstall 才把平台原生二进制放到 bin，跳过会得到不可用的占位文件

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="${HOME}/.local/bin"
NPM_PREFIX="${HOME}/.local"
OPENCODE_PACKAGE="@opencode/cli"
OPENCODE_VERSION="2.6.4"
OPENCODE_BIN="${BIN_DIR}/opencode2"
MIN_NODE_MAJOR="20"
NPM_REGISTRY=""
CONFIG_DIR="${HOME}/.config/opencode"
THEMES_SRC="${SCRIPT_DIR}/../configs/opencode2/themes"
THEMES_DEST="${CONFIG_DIR}/themes"
AGENTS_SRC="${SCRIPT_DIR}/../configs/opencode2/agents"
AGENTS_DEST="${CONFIG_DIR}/agents"

usage() {
    cat << EOF
用法: $0 [--registry URL] [--remove] [--update]

选项:
  --registry URL  使用指定 npm registry
  --remove        卸载 OpenCode（含同步的主题与子代理）
  --update        更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     使用 npmmirror npm registry

凭据另外由 install/opencode2-auth.py 从 .secrets 导入（sync: skip，手动执行）。
主题只同步文件，选中哪个主题由 ~/.config/opencode/cli.json 的 theme.name 决定（/themes 可切换）。
opencode.json 只补缺 compaction 默认键，其余内容（mcp 等）机器本地、不托管。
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

# 整文件托管 <src_dir> <dest_dir> <glob>: 只写仓库里有的文件，不动目标目录里的其它文件
sync_files() {
    local src_dir="$1" dest_dir="$2" glob="$3" src tmp
    for src in "$src_dir"/$glob; do
        [[ -f "$src" ]] || continue
        tmp="$(mktemp)"
        cp "$src" "$tmp"
        write_file_if_changed "${dest_dir}/$(basename "$src")" "$tmp"
    done
}

# 只删仓库同步过去的文件 <src_dir> <dest_dir> <glob>
remove_files() {
    local src_dir="$1" dest_dir="$2" glob="$3" src
    for src in "$src_dir"/$glob; do
        [[ -f "$src" ]] || continue
        remove_file "${dest_dir}/$(basename "$src")"
    done
}

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "OpenCode" || exit 0
    if command -v npm &>/dev/null; then
        npm uninstall -g --prefix "$NPM_PREFIX" "$OPENCODE_PACKAGE"
    else
        remove_file "$OPENCODE_BIN"
        remove_file "${BIN_DIR}/opencode"
        remove_dir "$NPM_PREFIX/lib/node_modules/@opencode/cli"
    fi
    remove_files "$THEMES_SRC" "$THEMES_DEST" '*.json'
    remove_files "$AGENTS_SRC" "$AGENTS_DEST" '*.md'
    exit 0
fi

if [[ "${CN:-}" == "1" && -z "$NPM_REGISTRY" ]]; then
    NPM_REGISTRY="https://registry.npmmirror.com"
fi

node_ready() {
    command -v node &>/dev/null &&
        command -v npm &>/dev/null &&
        node -e '
            process.exit(Number(process.versions.node.split(".")[0]) >= Number(process.argv[1]) ? 0 : 1);
        ' "$MIN_NODE_MAJOR" &>/dev/null
}

if ! node_ready; then
    echo "错误: OpenCode 需要 Node.js ${MIN_NODE_MAJOR}+ 和 npm，请先运行 install/compiler/node.sh" >&2
    echo "当前 node: $(node --version 2>/dev/null || echo missing)" >&2
    echo "当前 npm: $(npm --version 2>/dev/null || echo missing)" >&2
    exit 1
fi

local_version=""
if [[ -x "$OPENCODE_BIN" ]]; then
    local_version="$("$OPENCODE_BIN" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
fi

if [[ "$UPDATE" == "1" && ! -x "$OPENCODE_BIN" ]]; then
    echo "未安装，跳过: opencode2"
    exit 0
fi

# 放在版本早退之前，版本没变时 --update 也能把配置同步过去
sync_files "$THEMES_SRC" "$THEMES_DEST" '*.json'
sync_files "$AGENTS_SRC" "$AGENTS_DEST" '*.md'

# opencode.json 默认键：缺 compaction 才补（1M 窗口留 500k 余量 = 500k 触发压缩）；
# 已有 compaction 或 mcp 等机器本地内容一律不动
config_tmp="$(mktemp)"
if ! python3 - "$CONFIG_DIR/opencode.json" <<'PY' > "$config_tmp"
import json, sys
path = sys.argv[1]
try:
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
except FileNotFoundError:
    doc = {}
if "compaction" not in doc:
    doc = {"compaction": {"buffer": 500000}, **doc}
json.dump(doc, sys.stdout, ensure_ascii=False, indent=2)
sys.stdout.write("\n")
PY
then
    echo "警告: 跳过 opencode.json 默认键写入" >&2
elif [[ -s "$config_tmp" ]]; then
    write_file_if_changed "$CONFIG_DIR/opencode.json" "$config_tmp"
fi
rm -f "$config_tmp"

if [[ "$local_version" == "$OPENCODE_VERSION" ]]; then
    echo "OpenCode ${OPENCODE_VERSION} 已安装: $OPENCODE_BIN"
    exit 0
fi

if [[ -n "$local_version" ]]; then
    echo "当前 OpenCode: ${local_version} (${OPENCODE_BIN})"
    echo "目标 OpenCode: ${OPENCODE_VERSION}"
    confirm_update "opencode2: ${local_version} -> ${OPENCODE_VERSION}" || exit 0
else
    echo "OpenCode 未安装，将安装目标版本 ${OPENCODE_VERSION}"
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

npm_args+=("${OPENCODE_PACKAGE}@${OPENCODE_VERSION}")

echo "安装 OpenCode ${OPENCODE_VERSION}..."
npm "${npm_args[@]}"

echo "OpenCode 安装完成: $OPENCODE_BIN"
"$OPENCODE_BIN" --version
