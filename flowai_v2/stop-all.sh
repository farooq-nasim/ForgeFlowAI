#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="${SCRIPT_DIR}/.run"
BACKEND_PID_FILE="${RUN_DIR}/backend.pid"
FRONTEND_PID_FILE="${RUN_DIR}/frontend.pid"

BACKEND_PORT="${FLOWAI_V2_BACKEND_PORT:-8110}"
FRONTEND_PORT="${FLOWAI_V2_FRONTEND_PORT:-5176}"

stop_pid_file() {
  local pid_file="$1"
  if [[ -f "${pid_file}" ]]; then
    local pid
    pid="$(cat "${pid_file}" 2>/dev/null || true)"
    if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
      echo "Stopping flowai_v2 backend (PID ${pid})..."
      kill "${pid}" 2>/dev/null || true
      echo "flowai_v2 backend stopped"
    else
      echo "flowai_v2 backend not running"
    fi
    rm -f "${pid_file}"
  else
    echo "flowai_v2 backend not running"
  fi
}

stop_port_if_listening() {
  local port="$1"
  local pids
  pids="$(lsof -tiTCP:${port} -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${pids}" ]]; then
    echo "Releasing flowai_v2 backend port ${port} (PID ${pids})..."
    kill ${pids} 2>/dev/null || true
  fi
}

stop_pid_file "${BACKEND_PID_FILE}"
stop_pid_file "${FRONTEND_PID_FILE}"
stop_port_if_listening "${BACKEND_PORT}"
stop_port_if_listening "${FRONTEND_PORT}"
