#!/bin/bash

# 安装 Eclipse JDT Language Server（jdtls，官方 milestone 包固定版本，校验 sha256）到 ~/.local/jdtls
# jdtls 没有版本输出，用 ~/.local/share/configs-setup/versions/java-lsp 比对
# 上游只有官方源：国内镜像都不带 jdtls milestone 包，CN=1 也不换源，下载前确保代理可用
# 固定版本写在 JDTLS_VERSION；升级时从 Homebrew formula（jdtls.rb）取新版本号、文件名与 sha256

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

JDTLS_DIR="${HOME}/.local/jdtls"
BIN_DIR="${HOME}/.local/bin"
JDTLS_BIN="${BIN_DIR}/jdtls"
VERSIONS_DIR="${HOME}/.local/share/configs-setup/versions"
MARKER="${VERSIONS_DIR}/java-lsp"

JDTLS_VERSION="1.64.0"
JDTLS_TARBALL="jdt-language-server-${JDTLS_VERSION}-202612071418.tar.gz"
JDTLS_SHA256="3621cbc4649c676873676bfde8bcf07bf3ed08da19e04bd98ab8aff5debdf6fd"
JDTLS_URL="https://download.eclipse.org/jdtls/milestones/${JDTLS_VERSION}/${JDTLS_TARBALL}"
MIN_JAVA_MAJOR=25
CURL_USER_AGENT="configs-install-java-lsp"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 jdtls
  --update  更新已安装的工具（未安装则跳过）

依赖:
  Java ${MIN_JAVA_MAJOR}+（install/compiler/java.sh）与 python3（install/compiler/python.sh）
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
    confirm_remove "jdtls" || exit 0
    remove_file "$JDTLS_BIN"
    remove_dir "$JDTLS_DIR"
    remove_file "$MARKER"
    exit 0
fi

if [[ "$UPDATE" == "1" && ! -x "$JDTLS_BIN" ]]; then
    echo "未安装，跳过: $JDTLS_BIN"
    exit 0
fi

if [[ -x "$JDTLS_BIN" ]]; then
    if [[ "$UPDATE" != "1" ]]; then
        echo "jdtls 已安装: $JDTLS_BIN"
        exit 0
    fi
    if [[ "$(cat "$MARKER" 2>/dev/null)" == "$JDTLS_VERSION" ]]; then
        echo "jdtls 已是最新: $JDTLS_VERSION"
        exit 0
    fi
    confirm_update "jdtls -> $JDTLS_VERSION" || exit 0
fi

for dep in curl tar mktemp sed; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep"
        exit 1
    fi
done
require_sha256

# 启动脚本 bin/jdtls 是 python 写的
if ! command -v python3 &>/dev/null; then
    echo "错误: python3 未安装"
    echo "请先运行 install/compiler/python.sh"
    exit 1
fi

# macOS 自带的 /usr/bin/java 只是占位，-version 报错时这里取不到版本号；|| true 免得 pipefail 直接中止脚本
java_major="$(java -version 2>&1 | sed -n '1s/.*version "\([0-9][0-9]*\).*/\1/p' || true)"
if [[ -z "$java_major" || "$java_major" -lt "$MIN_JAVA_MAJOR" ]]; then
    echo "错误: jdtls 需要 Java ${MIN_JAVA_MAJOR}+，当前 java: ${java_major:-不可用}"
    echo "请先运行 install/compiler/java.sh"
    exit 1
fi

echo "安装 jdtls ${JDTLS_VERSION}（约 50MB）"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "$JDTLS_URL" -o "$tmp_dir/$JDTLS_TARBALL"
verify_sha256 "$tmp_dir/$JDTLS_TARBALL" "$JDTLS_SHA256"

rm -rf "$JDTLS_DIR"
mkdir -p "$JDTLS_DIR"
# 压缩包内容直接展开在顶层（bin、config_*、features、plugins）
tar -xzf "$tmp_dir/$JDTLS_TARBALL" -C "$JDTLS_DIR"

mkdir -p "$BIN_DIR"
ln -sf "${JDTLS_DIR}/bin/jdtls" "$JDTLS_BIN"

mkdir -p "$VERSIONS_DIR"
echo "$JDTLS_VERSION" > "$MARKER"

echo ""
echo "jdtls 安装完成: $JDTLS_BIN"
echo "  version: $JDTLS_VERSION"
echo "  Java: $java_major"
