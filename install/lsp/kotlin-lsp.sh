#!/bin/bash

# 安装 JetBrains 官方 Kotlin Language Server（kotlin-lsp，固定版本，校验 sha256）到 ~/.local/kotlin-lsp
# 官方只给 macOS 提供 brew 包装（x64 / arm64），Linux 用系统包管理器；非 macOS 直接报错
# 上游只有 JetBrains CDN，没有国内镜像，CN=1 也不换源
# 固定版本写在 KOTLIN_LSP_VERSION；升级前用 tools/latest-version.sh kotlin-lsp 查上游，
# sha256 取自 JetBrains/homebrew-utils 的 formula
# intellij-server --version 输出带 -EAP 后缀（271.3588.0-EAP），用 ~/.local/share/configs-setup/versions/kotlin-lsp 比对版本

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

INSTALL_DIR="${HOME}/.local/kotlin-lsp"
BIN_DIR="${HOME}/.local/bin"
SERVER="${INSTALL_DIR}/bin/intellij-server"
VERSIONS_DIR="${HOME}/.local/share/configs-setup/versions"
MARKER="${VERSIONS_DIR}/kotlin-lsp"

KOTLIN_LSP_VERSION="271.3588.0"
CURL_USER_AGENT="configs-install-kotlin-lsp"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 kotlin-lsp
  --update  更新已安装的工具（未安装则跳过）

说明:
  装出 bin/kotlin-lsp 与 bin/intellij-server 两个名字，指向同一个 intellij-server。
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
            usage >&2
            exit 1
            ;;
    esac
    shift
done

if [[ "$REMOVE" == "1" ]]; then
    confirm_remove "kotlin-lsp" || exit 0
    remove_file "${BIN_DIR}/kotlin-lsp"
    remove_file "${BIN_DIR}/intellij-server"
    remove_dir "$INSTALL_DIR"
    remove_file "$MARKER"
    exit 0
fi

if [[ "$UPDATE" == "1" && ! -x "$SERVER" ]]; then
    echo "未安装，跳过: $SERVER"
    exit 0
fi

if [[ -x "$SERVER" ]]; then
    if [[ "$UPDATE" != "1" ]]; then
        echo "kotlin-lsp 已安装: $SERVER"
        exit 0
    fi
    if [[ "$(cat "$MARKER" 2>/dev/null)" == "$KOTLIN_LSP_VERSION" ]]; then
        echo "kotlin-lsp 已是最新: $KOTLIN_LSP_VERSION"
        exit 0
    fi
    confirm_update "kotlin-lsp -> $KOTLIN_LSP_VERSION" || exit 0
fi

for dep in curl unzip uname mktemp; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep"
        exit 1
    fi
done
require_sha256

os=$(uname -s)
arch=$(uname -m)
case "$os/$arch" in
    Darwin/x86_64) archive="kotlin-server-${KOTLIN_LSP_VERSION}.sit"; sha256="75685e727b7bb0adcc9d17d9a955d108e4bf6e6c19a6ec838d97315da50cb85a" ;;
    Darwin/arm64) archive="kotlin-server-${KOTLIN_LSP_VERSION}-aarch64.sit"; sha256="db72f02b4a70936133d66ffbe7540bbed1da3740ab4822dc6684edd04e51b296" ;;
    *) echo "错误: kotlin-lsp 官方只提供 macOS 包（x64 / arm64），当前平台 ${os}/${arch} 请用系统包管理器"; exit 1 ;;
esac

echo "安装 kotlin-lsp ${KOTLIN_LSP_VERSION}（约 370MB）"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

curl -fL -H "User-Agent: ${CURL_USER_AGENT}" \
    "https://download.jetbrains.com/language-server/kotlin-server/${KOTLIN_LSP_VERSION}/${archive}" \
    -o "$tmp_dir/$archive"
verify_sha256 "$tmp_dir/$archive" "$sha256"

unzip -q "$tmp_dir/$archive" -d "$tmp_dir"
rm -rf "$INSTALL_DIR"
mkdir -p "$(dirname "$INSTALL_DIR")"
mv "$tmp_dir/kotlin-server-${KOTLIN_LSP_VERSION}" "$INSTALL_DIR"

mkdir -p "$BIN_DIR"
# nvim-lspconfig 的 kotlin_lsp 跑 intellij-server，上游 brew 装出来的名字是 kotlin-lsp，两个都给
ln -sf "$SERVER" "${BIN_DIR}/kotlin-lsp"
ln -sf "$SERVER" "${BIN_DIR}/intellij-server"

mkdir -p "$VERSIONS_DIR"
echo "$KOTLIN_LSP_VERSION" > "$MARKER"

echo ""
echo "kotlin-lsp 安装完成: $SERVER"
echo "  version: $KOTLIN_LSP_VERSION"
echo "  命令: kotlin-lsp / intellij-server（--stdio）"
