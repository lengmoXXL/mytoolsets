#!/bin/bash

# 安装/更新 zmux（GitHub Release 固定版本，校验 sha256）到 ~/.local/bin
# 固定版本写在 ZMUX_VERSION；升级前用 tools/latest-version.sh zmux 查上游

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"

BIN_DIR="${HOME}/.local/bin"
ZMUX_BIN="${BIN_DIR}/zmux"
ZMUXD_BIN="${BIN_DIR}/zmuxd"
ZMUX_CONNECT_BIN="${BIN_DIR}/zmux-connect"
ZMUX_VERSION="0.5.0"
CURL_USER_AGENT="configs-install-zmux"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 zmux（zmux、zmuxd、zmux-connect）
  --update  更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     通过国内代理下载 GitHub Release 文件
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
    confirm_remove "zmux（zmux、zmuxd、zmux-connect）" || exit 0
    remove_file "$ZMUX_BIN"
    remove_file "$ZMUXD_BIN"
    remove_file "$ZMUX_CONNECT_BIN"
    exit 0
fi

for dep in curl tar install mktemp sed head awk uname; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep"
        exit 1
    fi
done
require_sha256

local_version=""
if [[ -x "$ZMUX_BIN" ]]; then
    local_version=$("$ZMUX_BIN" --version 2>/dev/null | sed -n 's/.* \([0-9][0-9.]*\).*/\1/p' | head -1)
fi

if [[ -z "$local_version" ]]; then
    if [[ "$UPDATE" == "1" ]]; then
        echo "未安装，跳过: $ZMUX_BIN"
        exit 0
    fi
    echo "zmux 未安装，将安装目标版本 ${ZMUX_VERSION}"
elif [[ "$local_version" == "$ZMUX_VERSION" ]]; then
    echo "zmux ${ZMUX_VERSION} 已安装: $ZMUX_BIN"
    exit 0
else
    echo "当前 zmux: ${local_version}"
    echo "目标 zmux: ${ZMUX_VERSION}"
    confirm_update "zmux: ${local_version} -> ${ZMUX_VERSION}" || exit 0
fi

os=$(uname -s)
arch=$(uname -m)
case "$os/$arch" in
    Darwin/x86_64) target="macos-x64" ;;
    Darwin/arm64) target="macos-arm64" ;;
    Linux/x86_64) target="linux-x64" ;;
    Linux/aarch64 | Linux/arm64) target="linux-arm64" ;;
    *) echo "错误: 不支持的平台 ${os}/${arch}"; exit 1 ;;
esac

echo "安装 zmux $ZMUX_VERSION ($target)"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

tarball="zmux-${target}.tar.gz"
download_url="https://github.com/smithersai/zmux/releases/download/v${ZMUX_VERSION}/${tarball}"
if [[ "${CN:-}" == "1" ]]; then
    download_url="${GITHUB_RELEASE_PROXY}${download_url}"
fi

curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "$download_url" -o "$tmp_dir/$tarball"
curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "${download_url}.sha256" -o "$tmp_dir/$tarball.sha256"

expected_checksum=$(awk 'NR == 1 { print $1 }' "$tmp_dir/$tarball.sha256")
verify_sha256 "$tmp_dir/$tarball" "$expected_checksum"

tar -xzf "$tmp_dir/$tarball" -C "$tmp_dir"
mkdir -p "$BIN_DIR"
install -m 755 "$tmp_dir/zmux" "$ZMUX_BIN"
install -m 755 "$tmp_dir/zmuxd" "$ZMUXD_BIN"
install -m 755 "$tmp_dir/zmux-connect" "$ZMUX_CONNECT_BIN"

echo ""
echo "zmux 安装完成: $ZMUX_BIN"
"$ZMUX_BIN" --version
