#!/bin/bash

# 安装 Temurin JDK（Adoptium GitHub Release 固定版本，校验 sha256）到 ~/.local/java
# 固定版本写在 JAVA_VERSION / JAVA_BUILD；升级前用 tools/latest-version.sh java 查上游
# jdtls 需要 Java 25+（见 install/lsp/java-lsp.sh）

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

JAVA_DIR="${HOME}/.local/java"
BIN_DIR="${HOME}/.local/bin"
JAVA_VERSION="25.0.5.1"
JAVA_BUILD="2"
JAVA_FEATURE="${JAVA_VERSION%%.*}"
CURL_USER_AGENT="configs-install-java"
TUNA_ADOPTIUM="https://mirrors.tuna.tsinghua.edu.cn/Adoptium/${JAVA_FEATURE}/jdk"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 JDK（~/.local/java 与 ~/.local/bin 下的 java、javac、jar）
  --update  更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     从清华 Adoptium 镜像下载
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
    confirm_remove "Java ${JAVA_VERSION}" || exit 0
    remove_dir "$JAVA_DIR"
    remove_file "${BIN_DIR}/java"
    remove_file "${BIN_DIR}/javac"
    remove_file "${BIN_DIR}/jar"
    exit 0
fi

for dep in curl tar uname mktemp sed; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep"
        exit 1
    fi
done
require_sha256

os=$(uname -s)
arch=$(uname -m)
case "$os/$arch" in
    Darwin/x86_64) jdk_os="mac"; jdk_arch="x64"; sha256="b4b96fb7b9babd1b4faab1238e1835d0d7dd77b0690d220643c749a9ac00db36" ;;
    Darwin/arm64) jdk_os="mac"; jdk_arch="aarch64"; sha256="248353ea41be39d5d2c1c67c7ce0ae4d1668966aacd0c5308464bc1be42f677b" ;;
    Linux/x86_64) jdk_os="linux"; jdk_arch="x64"; sha256="760f91b22c3efc9bd1b64ff950598231be82928cc807e30691a0e7a2995a62c0" ;;
    Linux/aarch64 | Linux/arm64) jdk_os="linux"; jdk_arch="aarch64"; sha256="c37879e0d08eeb1baa69fcbb7758cd455b7b1c0ceab1e2a136ccb1713c530984" ;;
    *) echo "错误: 不支持的平台 ${os}/${arch}"; exit 1 ;;
esac

# macOS 的包多一层 Contents/Home
if [[ "$os" == "Darwin" ]]; then
    jdk_bin="${JAVA_DIR}/Contents/Home/bin"
else
    jdk_bin="${JAVA_DIR}/bin"
fi

local_version=""
if [[ -x "${jdk_bin}/java" ]]; then
    # 装坏（解压中断等）时 java -version 会失败；|| true 让它落到下面的"未安装"分支重装，而不是在 pipefail 下无声中止
    local_version="$("${jdk_bin}/java" -version 2>&1 | sed -n '1s/.*version "\([^"]*\)".*/\1/p' || true)"
fi

if [[ -z "$local_version" ]]; then
    if [[ "$UPDATE" == "1" ]]; then
        echo "未安装，跳过: java"
        exit 0
    fi
    echo "Java 未安装，将安装目标版本 ${JAVA_VERSION}"
elif [[ "$local_version" == "$JAVA_VERSION" ]]; then
    echo "Java ${JAVA_VERSION} 已安装: ${JAVA_DIR}"
    exit 0
else
    echo "当前 Java: ${local_version}"
    echo "目标 Java: ${JAVA_VERSION}"
    confirm_update "java: ${local_version} -> ${JAVA_VERSION}" || exit 0
fi

# 资产名是 <版本>_<构建号>；tag 里的 + 号在 URL 里要写成 %2B
tarball="OpenJDK${JAVA_FEATURE}U-jdk_${jdk_arch}_${jdk_os}_hotspot_${JAVA_VERSION}_${JAVA_BUILD}.tar.gz"
if [[ "${CN:-}" == "1" ]]; then
    download_url="${TUNA_ADOPTIUM}/${jdk_arch}/${jdk_os}/${tarball}"
else
    download_url="https://github.com/adoptium/temurin${JAVA_FEATURE}-binaries/releases/download/jdk-${JAVA_VERSION}%2B${JAVA_BUILD}/${tarball}"
fi

echo "安装 Java ${JAVA_VERSION} (${jdk_os}/${jdk_arch})"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "$download_url" -o "$tmp_dir/$tarball"
verify_sha256 "$tmp_dir/$tarball" "$sha256"

rm -rf "$JAVA_DIR"
mkdir -p "$JAVA_DIR"
# 压缩包顶层就是 jdk-<版本> 目录
tar -xzf "$tmp_dir/$tarball" -C "$JAVA_DIR" --strip-components=1

mkdir -p "$BIN_DIR"
ln -sf "${jdk_bin}/java" "${BIN_DIR}/java"
ln -sf "${jdk_bin}/javac" "${BIN_DIR}/javac"
ln -sf "${jdk_bin}/jar" "${BIN_DIR}/jar"

echo ""
echo "Java 安装完成: ${JAVA_DIR}"
echo "  JAVA_HOME: ${jdk_bin%/bin}"
"${BIN_DIR}/java" -version
