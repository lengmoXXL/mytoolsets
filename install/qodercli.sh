#!/usr/bin/env bash
# 安装 Qoder CLI CN（npm 固定版本）+ 百炼 BYOK 配置（~/.qoder-cn/settings.json）与 refine skill
# 用法: ./install/qodercli.sh [--registry URL] [--remove] [--update]
#   --update  未安装则跳过；版本或配置不一致时确认后更新
#   --remove  卸载 Qoder CLI CN（CLI + refine skill）
#   CN=1      走国内镜像（npmmirror）
# key 不落盘：settings.json 写 ${DASHSCOPE_API_KEY}，qoder 加载配置时插值；
# 该变量由 ~/.config/env.d/pi.sh 从仓库 .secrets/ai-providers.json 的 bailian 导出
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../tools/common.sh"

# 查上游最新版本: tools/latest-version.sh qodercli
QODER_PACKAGE="@qodercn-ai/qoderclicn"
QODER_VERSION="1.1.104"
BIN_DIR="${HOME}/.local/bin"
NPM_PREFIX="${HOME}/.local"
QODER_BIN="${BIN_DIR}/qoderclicn"
CONFIG_TARGET="${HOME}/.qoder-cn"
CONFIG_SOURCE="$SCRIPT_DIR/../configs/qoder-cn"
REFINE_SRC="$CONFIG_SOURCE/skills/refine"
REFINE_DEST="$CONFIG_TARGET/skills/refine"
MIN_NODE_MAJOR=20
NPM_REGISTRY=""

REMOVE=0
UPDATE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --registry)
            [[ $# -ge 2 ]] || { echo "--registry 需要 URL 参数" >&2; exit 1; }
            NPM_REGISTRY="$2"
            shift 2
            ;;
        --remove) REMOVE=1; shift ;;
        --update) UPDATE=1; shift ;;
        *) echo "未知参数: $1" >&2; exit 1 ;;
    esac
done

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "Qoder CLI CN（CLI + refine skill）" || exit 0
    if command -v npm &>/dev/null; then
        npm uninstall -g --prefix "$NPM_PREFIX" "$QODER_PACKAGE"
    else
        remove_file "$QODER_BIN"
        remove_file "${BIN_DIR}/qodercn"
        remove_dir "$NPM_PREFIX/lib/node_modules/@qodercn-ai/qoderclicn"
    fi
    remove_dir "$REFINE_DEST"
    echo "Qoder CLI CN 已卸载"
    exit 0
fi

if [[ "${CN:-}" == "1" && -z "$NPM_REGISTRY" ]]; then
    NPM_REGISTRY="https://registry.npmmirror.com"
fi

install_cli=1
if [[ "$UPDATE" == "1" ]]; then
    if [[ ! -x "$QODER_BIN" ]]; then
        echo "未安装，跳过: $QODER_BIN"
        exit 0
    fi
    current="$("$QODER_BIN" --version)"
    if [[ "$current" == "$QODER_VERSION" ]]; then
        echo "Qoder CLI CN 已是 ${QODER_VERSION}，跳过安装"
        install_cli=0
    elif ! confirm_update "Qoder CLI CN ${current} -> ${QODER_VERSION}"; then
        install_cli=0
    fi
fi

if [[ "$install_cli" == "1" ]]; then
    node_ready() {
        command -v node &>/dev/null &&
            command -v npm &>/dev/null &&
            node -e '
                process.exit(Number(process.versions.node.split(".")[0]) >= Number(process.argv[1]) ? 0 : 1);
            ' "$MIN_NODE_MAJOR" &>/dev/null
    }
    if ! node_ready; then
        echo "错误: Qoder CLI CN 需要 Node.js ${MIN_NODE_MAJOR}+ 和 npm，请先运行 install/compiler/node.sh" >&2
        echo "当前 node: $(node --version 2>/dev/null || echo missing)" >&2
        echo "当前 npm: $(npm --version 2>/dev/null || echo missing)" >&2
        exit 1
    fi
    # Glob/Grep 工具依赖 ripgrep；--ignore-scripts 跳过了包自带的可用性提示
    command -v rg &>/dev/null || { echo "错误: 缺少依赖 rg，请先运行 install/ripgrep.sh" >&2; exit 1; }

    npm_args=(
        install -g
        --ignore-scripts
        --prefix "$NPM_PREFIX"
        --no-fund
        --no-audit
    )
    if [[ -n "$NPM_REGISTRY" ]]; then
        npm_args+=(--registry "$NPM_REGISTRY")
    fi
    npm_args+=("${QODER_PACKAGE}@${QODER_VERSION}")

    echo "安装 Qoder CLI CN ${QODER_VERSION}..."
    npm "${npm_args[@]}"
    "$QODER_BIN" --version
fi

# settings.json 由 qoder 运行时改写（permissions.trustDirectories 等），不能整文件托管；
# 只同步仓库声明的 providers，其余键原样保留。
command -v python3 &>/dev/null || { echo "错误: 缺少依赖 python3，请先运行 install/compiler/python.sh" >&2; exit 1; }
settings_tmp="$(mktemp)"
if ! python3 - "$CONFIG_TARGET/settings.json" "$CONFIG_SOURCE/settings.json" > "$settings_tmp" <<'PY'
import json, sys

path, source = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as f:
        text = f.read()
except FileNotFoundError:
    text = ""
try:
    doc = json.loads(text) if text.strip() else {}
except json.JSONDecodeError as e:
    sys.exit(f"错误: 解析 {path} 失败: {e}")
with open(source, encoding="utf-8") as f:
    wanted = json.load(f)["providers"]
providers = doc.get("providers", {})
if all(providers.get(k) == v for k, v in wanted.items()):
    sys.stdout.write(text)
else:
    doc["providers"] = {**providers, **wanted}
    print(json.dumps(doc, indent=2, ensure_ascii=False))
PY
then
    rm -f "$settings_tmp"
    exit 1
fi
write_file_if_changed "$CONFIG_TARGET/settings.json" "$settings_tmp"

if [[ ! -f "$REFINE_SRC/SKILL.md" ]]; then
    echo "Missing skill source: $REFINE_SRC" >&2
    exit 1
fi
mkdir -p "$(dirname "$REFINE_DEST")"
refine_changes="$(rsync -nai --delete "$REFINE_SRC/" "$REFINE_DEST/")"
if [[ -n "$refine_changes" ]]; then
    echo "$refine_changes"
    if [[ "$UPDATE" != "1" ]] || confirm_update "refine skill"; then
        mkdir -p "$REFINE_DEST"
        rsync -ai --delete "$REFINE_SRC/" "$REFINE_DEST/"
        echo "refine skill 已更新: $REFINE_DEST"
    fi
fi

echo ""
echo "Qoder CLI CN 安装完成: $QODER_BIN"
