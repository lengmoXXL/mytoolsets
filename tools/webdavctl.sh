#!/bin/bash
# 管理本地 WebDAV 服务（rclone serve webdav）
# 用法: webdavctl [start|stop|restart|status|url]

set -euo pipefail

WEBDAV_ROOT="${WEBDAV_ROOT:-${HOME}/Desktop/webdav}"
WEBDAV_PORT="${WEBDAV_PORT:-8080}"
WEBDAV_ADDR="${WEBDAV_ADDR:-0.0.0.0}"
STATE_DIR="${HOME}/.local/share/webdav"
PID_FILE="${STATE_DIR}/webdav.pid"
LOG_FILE="${STATE_DIR}/webdav.log"
RCLONE_BIN="${HOME}/.local/bin/rclone"

usage() {
    cat << EOF
用法: $0 [start|stop|restart|status|url]

命令:
  start    启动 WebDAV 服务
  stop     停止 WebDAV 服务
  restart  重启 WebDAV 服务
  status   查看运行状态（默认）
  url      输出访问地址

环境变量:
  WEBDAV_ROOT   共享目录，默认 ~/Desktop/webdav
  WEBDAV_PORT   监听端口，默认 8080
  WEBDAV_ADDR   监听地址，默认 0.0.0.0
EOF
}

running_pid() {
    [[ -f "$PID_FILE" ]] || return 1
    local pid cmd
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    [[ "$pid" =~ ^[0-9]+$ ]] || return 1
    kill -0 "$pid" 2>/dev/null || return 1
    cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    [[ "$cmd" == *"serve webdav"* ]] || return 1
    printf '%s\n' "$pid"
}

lan_ip() {
    case "$(uname -s)" in
        Darwin)
            ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true
            ;;
        *)
            hostname -I 2>/dev/null | awk '{print $1}' || true
            ;;
    esac
}

print_urls() {
    case "$WEBDAV_ADDR" in
        0.0.0.0 | ::)
            echo "本机访问: http://127.0.0.1:${WEBDAV_PORT}"
            local ip
            ip="$(lan_ip)"
            if [[ -n "$ip" ]]; then
                echo "局域网访问: http://${ip}:${WEBDAV_PORT}"
            fi
            ;;
        *)
            echo "访问地址: http://${WEBDAV_ADDR}:${WEBDAV_PORT}"
            ;;
    esac
    echo "共享目录: ${WEBDAV_ROOT}"
}

start_service() {
    if [[ ! -x "$RCLONE_BIN" ]]; then
        echo "错误: 未找到 rclone，请先运行 install/webdav.sh" >&2
        return 1
    fi
    mkdir -p "$WEBDAV_ROOT" "$STATE_DIR"

    local pid
    if pid="$(running_pid)"; then
        echo "WebDAV 已在运行 (pid ${pid})"
        print_urls
        return 0
    fi
    rm -f "$PID_FILE"

    nohup "$RCLONE_BIN" serve webdav "$WEBDAV_ROOT" --addr "${WEBDAV_ADDR}:${WEBDAV_PORT}" >> "$LOG_FILE" 2>&1 &
    pid=$!
    echo "$pid" > "$PID_FILE"

    sleep 1
    if ! kill -0 "$pid" 2>/dev/null; then
        echo "错误: WebDAV 启动失败，日志:" >&2
        tail -n 20 "$LOG_FILE" >&2 || true
        rm -f "$PID_FILE"
        return 1
    fi

    echo "WebDAV 已启动 (pid ${pid})"
    print_urls
    echo "日志: ${LOG_FILE}"
}

stop_service() {
    local pid
    if pid="$(running_pid)"; then
        kill "$pid" 2>/dev/null || true
        local i
        for i in 1 2 3 4 5; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
        done
        if kill -0 "$pid" 2>/dev/null; then
            kill -9 "$pid" 2>/dev/null || true
        fi
        echo "WebDAV 已停止 (pid ${pid})"
    else
        echo "WebDAV 未运行"
    fi
    rm -f "$PID_FILE"
}

status_service() {
    local pid
    if pid="$(running_pid)"; then
        echo "WebDAV 运行中 (pid ${pid})"
        print_urls
        echo "日志: ${LOG_FILE}"
        return 0
    fi
    echo "WebDAV 未运行"
    return 1
}

case "${1:-status}" in
    start)
        start_service
        ;;
    stop)
        stop_service
        ;;
    restart)
        stop_service
        start_service
        ;;
    status)
        status_service
        ;;
    url)
        print_urls
        ;;
    -h | --help)
        usage
        ;;
    *)
        usage >&2
        exit 1
        ;;
esac
