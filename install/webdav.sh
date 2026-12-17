#!/bin/bash
# 安装/更新 rclone（GitHub Release 固定版本 + sha256 校验）并启用本地 WebDAV 服务
# 固定版本写在 RCLONE_VERSION；升级前用 tools/latest-version.sh rclone/rclone 查上游
# 用法: ./install/webdav.sh [--remove] [--update]；CN=1 走国内代理
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)/common.sh"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="${HOME}/.local/bin"
RCLONE_BIN="${BIN_DIR}/rclone"
WEBDAVCTL_SRC="${SCRIPT_DIR}/../tools/webdavctl.sh"
WEBDAVCTL_BIN="${BIN_DIR}/webdavctl"
WEBDAV_ROOT="${HOME}/Desktop/webdav"
STATE_DIR="${HOME}/.local/share/webdav"
RCLONE_VERSION="1.76.1"
CURL_USER_AGENT="configs-install-webdav"
GITHUB_RELEASE_PROXY="https://gh-proxy.com/"

usage() {
    cat << EOF
用法: $0 [--remove] [--update]

选项:
  --remove  卸载 rclone 与 webdavctl（保留桌面共享目录）
  --update  更新已安装的工具（未安装则跳过）

环境变量:
  CN=1     通过国内代理下载 GitHub Release 文件
EOF
}

UPDATE=0
REMOVE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --remove) REMOVE=1 ;;
        --update) UPDATE=1 ;;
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
    confirm_remove "webdav（rclone + webdavctl）" || exit 0
    if [[ -x "$WEBDAVCTL_BIN" ]]; then
        "$WEBDAVCTL_BIN" stop >/dev/null 2>&1 || true
    fi
    remove_file "$RCLONE_BIN"
    remove_file "$WEBDAVCTL_BIN"
    remove_dir "$STATE_DIR"
    echo "已保留共享目录: ${WEBDAV_ROOT}"
    exit 0
fi

if [[ "$UPDATE" == "1" && ! -x "$RCLONE_BIN" && ! -e "$WEBDAVCTL_BIN" ]]; then
    echo "未安装，跳过: webdav"
    exit 0
fi

for dep in curl unzip install mktemp uname awk sed head; do
    if ! command -v "$dep" &>/dev/null; then
        echo "错误: 缺少依赖 $dep" >&2
        exit 1
    fi
done
require_sha256

if [[ ! -f "$WEBDAVCTL_SRC" ]]; then
    echo "错误: 源脚本不存在: ${WEBDAVCTL_SRC}" >&2
    exit 1
fi

was_running=0
if [[ -x "$WEBDAVCTL_BIN" ]] && "$WEBDAVCTL_BIN" status >/dev/null 2>&1; then
    was_running=1
fi
fresh=0
if [[ ! -x "$RCLONE_BIN" || ! -e "$WEBDAVCTL_BIN" ]]; then
    fresh=1
fi

local_version=""
if [[ -x "$RCLONE_BIN" ]]; then
    local_version="$("$RCLONE_BIN" version 2>/dev/null | sed -n 's/^rclone v\([0-9][0-9.]*\).*/\1/p' | head -1)"
fi

need_install=1
if [[ -z "$local_version" ]]; then
    echo "rclone 未安装，将安装目标版本 ${RCLONE_VERSION}"
elif [[ "$local_version" == "$RCLONE_VERSION" ]]; then
    echo "rclone ${RCLONE_VERSION} 已安装: ${RCLONE_BIN}"
    need_install=0
else
    echo "当前 rclone: ${local_version} (${RCLONE_BIN})"
    echo "目标 rclone: ${RCLONE_VERSION}"
    confirm_update "webdav (rclone): ${local_version} -> ${RCLONE_VERSION}" || exit 0
fi

if [[ "$need_install" == "1" ]]; then
    os=$(uname -s)
    arch=$(uname -m)
    case "$os/$arch" in
        Darwin/x86_64) target="osx-amd64" ;;
        Darwin/arm64) target="osx-arm64" ;;
        Linux/x86_64) target="linux-amd64" ;;
        Linux/aarch64 | Linux/arm64) target="linux-arm64" ;;
        *) echo "错误: 不支持的平台 ${os}/${arch}" >&2; exit 1 ;;
    esac

    tmp_dir=$(mktemp -d)
    trap 'rm -rf "$tmp_dir"' EXIT
    asset="rclone-v${RCLONE_VERSION}-${target}.zip"
    base_url="https://github.com/rclone/rclone/releases/download/v${RCLONE_VERSION}"
    if [[ "${CN:-}" == "1" ]]; then
        base_url="${GITHUB_RELEASE_PROXY}${base_url}"
    fi

    echo "下载 rclone ${RCLONE_VERSION} (${target})..."
    curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "${base_url}/${asset}" -o "${tmp_dir}/${asset}"
    curl -fL -H "User-Agent: ${CURL_USER_AGENT}" "${base_url}/SHA256SUMS" -o "${tmp_dir}/SHA256SUMS"

    expected="$(awk -v asset="$asset" '$2 == asset { print $1 }' "${tmp_dir}/SHA256SUMS")"
    if [[ -z "$expected" ]]; then
        echo "错误: SHA256SUMS 中找不到 ${asset}" >&2
        exit 1
    fi
    verify_sha256 "${tmp_dir}/${asset}" "$expected"

    unzip -q "${tmp_dir}/${asset}" -d "$tmp_dir"
    mkdir -p "$BIN_DIR"
    install -m 755 "${tmp_dir}/${asset%.zip}/rclone" "$RCLONE_BIN"
    echo "rclone 安装完成: ${RCLONE_BIN}"
    "$RCLONE_BIN" version | head -1
fi

ctl_pending=0
if [[ ! -e "$WEBDAVCTL_BIN" ]] || ! cmp -s "$WEBDAVCTL_SRC" "$WEBDAVCTL_BIN"; then
    ctl_pending=1
fi
tmp_ctl="$(mktemp)"
cp "$WEBDAVCTL_SRC" "$tmp_ctl"
chmod 755 "$tmp_ctl"
write_file_if_changed "$WEBDAVCTL_BIN" "$tmp_ctl"
chmod 755 "$WEBDAVCTL_BIN"
if [[ "$ctl_pending" == "1" ]] && ! cmp -s "$WEBDAVCTL_SRC" "$WEBDAVCTL_BIN"; then
    ctl_pending=0
fi

mkdir -p "$WEBDAV_ROOT"
echo "共享目录: ${WEBDAV_ROOT}"

if [[ "$was_running" == "1" ]]; then
    if [[ "$need_install" == "1" || "$ctl_pending" == "1" ]]; then
        "$WEBDAVCTL_BIN" restart
    else
        "$WEBDAVCTL_BIN" status
    fi
elif [[ "$fresh" == "1" ]]; then
    "$WEBDAVCTL_BIN" start
fi
