#!/bin/bash
# 安装/更新 OpenCode v2 原生二进制（GitHub Release 固定版本，校验 sha256）到 ~/.local/bin，
# 并同步 configs/opencode2 下的主题与 refine-checker 子代理
# 固定版本写在 OPENCODE_VERSION；升级前用 tools/latest-version.sh opencode 查上游

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="${HOME}/.local/bin"
NPM_PREFIX="${HOME}/.local"
OPENCODE_BIN="${BIN_DIR}/opencode2"
OPENCODE_ALIAS="${BIN_DIR}/opencode"
OPENCODE_LEGACY_DIR="${HOME}/.local/share/opencode-legacy"
OPENCODE_VERSION="2.6.7"
# 老 glibc 系统使用的打包构建；升级 OPENCODE_VERSION 时同步更新 sha256
OPENCODE_LEGACY_REPO="pedropombeiro/opencode-legacy-glibc"
OPENCODE_LEGACY_SHA256="9296feeac71b86bc00e2ac6146cb735d30dd2706e4c575c1f41e4fea8cd7d8d3"
CURL_USER_AGENT="configs-install-opencode"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"
CONFIG_DIR="${HOME}/.config/opencode"
THEMES_SRC="${SCRIPT_DIR}/../configs/opencode2/themes"
THEMES_DEST="${CONFIG_DIR}/themes"
AGENTS_SRC="${SCRIPT_DIR}/../configs/opencode2/agents"
AGENTS_DEST="${CONFIG_DIR}/agents"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 OpenCode（含同步的主题与子代理）
  --update  更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     通过国内代理下载 GitHub Release 文件

凭据另外由 install/opencode2-auth.py 从 .secrets 导入（sync: skip，手动执行）。
主题只同步文件，选中哪个主题由 ~/.config/opencode/cli.json 的 theme.name 决定（/themes 可切换）。
opencode.json 只补缺 compaction 默认键，其余内容（mcp 等）机器本地、不托管。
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

cleanup_legacy_node_install() {
    remove_dir "${NPM_PREFIX}/lib/node_modules/@opencode/cli"
    rmdir "${NPM_PREFIX}/lib/node_modules/@opencode" 2>/dev/null || true
}

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "OpenCode" || exit 0
    remove_file "$OPENCODE_BIN"
    remove_file "$OPENCODE_ALIAS"
    cleanup_legacy_node_install
    remove_dir "$OPENCODE_LEGACY_DIR"
    remove_files "$THEMES_SRC" "$THEMES_DEST" '*.json'
    remove_files "$AGENTS_SRC" "$AGENTS_DEST" '*.md'
    exit 0
fi

for dep in curl awk mktemp uname; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep" >&2
        exit 1
    fi
done
require_sha256

local_version=""
install_kind="missing"
if [[ -x "$OPENCODE_BIN" ]]; then
    local_version="$("$OPENCODE_BIN" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    if [[ -L "$OPENCODE_BIN" ]]; then
        link_target="$(readlink "$OPENCODE_BIN" 2>/dev/null || true)"
        case "$link_target" in
            "$OPENCODE_LEGACY_DIR"/*) install_kind="legacy" ;;
            *) install_kind="npm" ;;
        esac
    else
        install_kind="native"
    fi
fi

if [[ "$UPDATE" == "1" && ! -x "$OPENCODE_BIN" ]]; then
    cleanup_legacy_node_install
    remove_dir "$OPENCODE_LEGACY_DIR"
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
    if [[ "$install_kind" == "legacy" ]]; then
        cleanup_legacy_node_install
        echo "OpenCode ${OPENCODE_VERSION} 已安装（legacy glibc 构建）: $OPENCODE_BIN"
        exit 0
    elif [[ "$install_kind" == "npm" ]]; then
        echo "OpenCode ${OPENCODE_VERSION} 当前为 npm 符号链接 (${OPENCODE_BIN})"
        echo "将切换为原生二进制"
        confirm_update "opencode2: npm -> native" || exit 0
    else
        cleanup_legacy_node_install
        remove_dir "$OPENCODE_LEGACY_DIR"
        echo "OpenCode ${OPENCODE_VERSION} 已安装: $OPENCODE_BIN"
        exit 0
    fi
elif [[ -n "$local_version" ]]; then
    echo "当前 OpenCode: ${local_version} (${OPENCODE_BIN})"
    echo "目标 OpenCode: ${OPENCODE_VERSION}"
    confirm_update "opencode2: ${local_version} -> ${OPENCODE_VERSION}" || exit 0
else
    echo "OpenCode 未安装，将安装目标版本 ${OPENCODE_VERSION}"
fi

os=$(uname -s)
arch=$(uname -m)
libc_suffix=""
glibc_old=0
glibc_version=""
if [[ "$os" == "Linux" ]]; then
    if (command -v ldd &>/dev/null && ldd --version 2>&1 | grep -qi musl) ||
        ls /lib/ld-musl-*.so.1 &>/dev/null; then
        libc_suffix="-musl"
    else
        if command -v getconf &>/dev/null; then
            glibc_version="$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{ print $2 }' || true)"
        fi
        if [[ -z "$glibc_version" ]] && command -v ldd &>/dev/null; then
            glibc_version="$(ldd --version 2>&1 | head -1 | grep -oE '[0-9]+\.[0-9]+' | tail -1 || true)"
        fi
        if [[ "$glibc_version" =~ ^[0-9]+\.[0-9]+$ ]]; then
            glibc_major="${glibc_version%%.*}"
            glibc_minor="${glibc_version#*.}"
            glibc_minor="${glibc_minor%%.*}"
            # 官方构建要求 glibc 2.34+，更旧系统改用 legacy glibc 打包构建
            if ((glibc_major < 2 || (glibc_major == 2 && glibc_minor < 34))); then
                glibc_old=1
            fi
        fi
    fi
fi

release_repo="anomalyco/opencode"
legacy_layout=0
expected=""
case "$os/$arch" in
    Darwin/arm64 | Darwin/aarch64)
        asset="opencode-darwin-arm64.zip"
        ;;
    Darwin/x86_64)
        asset="opencode-darwin-x64.zip"
        ;;
    Linux/x86_64)
        if [[ "$glibc_old" == "1" ]]; then
            echo "检测到旧 glibc ${glibc_version}，使用 legacy glibc 构建"
            release_repo="$OPENCODE_LEGACY_REPO"
            asset="opencode-v${OPENCODE_VERSION}-linux-x64-legacy-glibc.tar.gz"
            legacy_layout=1
            expected="$OPENCODE_LEGACY_SHA256"
        else
            asset="opencode-linux-x64${libc_suffix}.tar.gz"
        fi
        ;;
    Linux/aarch64 | Linux/arm64)
        if [[ "$glibc_old" == "1" ]]; then
            echo "错误: 当前 glibc ${glibc_version} 过旧，legacy glibc 构建仅提供 Linux x86_64" >&2
            exit 1
        fi
        asset="opencode-linux-arm64${libc_suffix}.tar.gz"
        ;;
    *)
        echo "错误: 不支持的平台 ${os}/${arch}" >&2
        exit 1
        ;;
esac

tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT
base_url="https://github.com/${release_repo}/releases/download/v${OPENCODE_VERSION}"
if [[ "${CN:-}" == "1" ]]; then
    base_url="${GITHUB_RELEASE_PROXY}${base_url}"
fi

echo "下载 OpenCode ${OPENCODE_VERSION} (${asset})..."
curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "${base_url}/${asset}" -o "${tmp_dir}/${asset}"
if [[ -z "$expected" ]]; then
    curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "${base_url}/SHA256SUMS" -o "${tmp_dir}/SHA256SUMS"
    expected="$(awk -v asset="$asset" '$2 == asset { print $1 }' "${tmp_dir}/SHA256SUMS")"
    if [[ -z "$expected" ]]; then
        echo "错误: SHA256SUMS 中找不到 ${asset}" >&2
        exit 1
    fi
fi
verify_sha256 "${tmp_dir}/${asset}" "$expected"

extract_dir="${tmp_dir}/extract"
mkdir -p "$extract_dir"
case "$asset" in
    *.zip)
        if ! command -v unzip &>/dev/null; then
            echo "错误: 缺少依赖 unzip" >&2
            exit 1
        fi
        unzip -q "${tmp_dir}/${asset}" -d "$extract_dir"
        ;;
    *.tar.gz)
        if ! command -v tar &>/dev/null; then
            echo "错误: 缺少依赖 tar" >&2
            exit 1
        fi
        tar -xzf "${tmp_dir}/${asset}" -C "$extract_dir"
        ;;
esac

if [[ "$legacy_layout" == "1" ]]; then
    if [[ ! -x "${extract_dir}/opencode/bin/opencode" ]]; then
        echo "错误: legacy 压缩包中缺少 opencode/bin/opencode" >&2
        exit 1
    fi
    mkdir -p "$BIN_DIR" "$(dirname "$OPENCODE_LEGACY_DIR")"
    tmp_legacy="${OPENCODE_LEGACY_DIR}.tmp.$$"
    rm -rf "$tmp_legacy"
    mkdir -p "$tmp_legacy"
    cp -Rp "${extract_dir}/opencode/." "$tmp_legacy/"
    rm -rf "$OPENCODE_LEGACY_DIR"
    mv "$tmp_legacy" "$OPENCODE_LEGACY_DIR"
    rm -f "$OPENCODE_BIN" "$OPENCODE_ALIAS"
    ln -sfn "${OPENCODE_LEGACY_DIR}/bin/opencode" "$OPENCODE_BIN"
    ln -sfn opencode2 "$OPENCODE_ALIAS"
else
    if [[ ! -f "${extract_dir}/opencode" ]]; then
        echo "错误: 压缩包中缺少 opencode 二进制" >&2
        exit 1
    fi
    mkdir -p "$BIN_DIR"
    tmp_bin="${BIN_DIR}/.opencode2.tmp.$$"
    install -m 755 "${extract_dir}/opencode" "$tmp_bin"
    rm -f "$OPENCODE_BIN"
    mv -f "$tmp_bin" "$OPENCODE_BIN"
    rm -f "$OPENCODE_ALIAS"
    ln -sfn opencode2 "$OPENCODE_ALIAS"
    remove_dir "$OPENCODE_LEGACY_DIR"
fi
cleanup_legacy_node_install

echo "OpenCode 安装完成: $OPENCODE_BIN"
"$OPENCODE_BIN" --version
