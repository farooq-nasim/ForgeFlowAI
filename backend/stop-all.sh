#!/bin/bash
# MeridianFlowAI - Stop All Services
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
RUN_DIR="${PROJECT_ROOT}/.run"
BACKEND_PID_FILE="${RUN_DIR}/backend.pid"
FRONTEND_PID_FILE="${RUN_DIR}/frontend.pid"
BACKEND_PORT="${MERIDIAN_BACKEND_PORT:-8010}"
FRONTEND_PORT="${MERIDIAN_FRONTEND_PORT:-5175}"

stop_pid_file() {
    local pid_file="$1"
    local label="$2"
    if [[ -f "${pid_file}" ]]; then
        local pid
        pid="$(cat "${pid_file}" 2>/dev/null || true)"
        if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
            echo "${label}..."
            kill "${pid}" 2>/dev/null || true
            echo "   ${label%%...} stopped"
        else
            echo "✓ ${label%%...} not running"
        fi
        rm -f "${pid_file}"
    else
        echo "✓ ${label%%...} not running"
    fi
}

stop_port_if_listening() {
    local port="$1"
    local label="$2"
    local pids
    pids="$(lsof -tiTCP:${port} -sTCP:LISTEN 2>/dev/null || true)"
    if [[ -n "${pids}" ]]; then
        echo "${label} on port ${port}..."
        kill ${pids} 2>/dev/null || true
        echo "   ${label} stopped"
    fi
}

echo "🛑 Stopping MeridianFlowAI..."

echo "📦 Stopping Backend"
stop_pid_file "${BACKEND_PID_FILE}" "Backend..."
stop_port_if_listening "${BACKEND_PORT}" "Backend"

echo "🌐 Stopping Frontend"
stop_pid_file "${FRONTEND_PID_FILE}" "Frontend..."
stop_port_if_listening "${FRONTEND_PORT}" "Frontend"

echo ""
echo "✅ All services stopped!"
echo ""
echo "Note: PostgreSQL (Postgres.app) and Ollama are still running."
echo "To stop them, quit the apps manually."
