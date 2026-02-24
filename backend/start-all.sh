#!/bin/bash
# MeridianFlowAI - Start All Services
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${PROJECT_ROOT}/backend"
FRONTEND_DIR="${PROJECT_ROOT}/frontend"
RUN_DIR="${PROJECT_ROOT}/.run"
BACKEND_PID_FILE="${RUN_DIR}/backend.pid"
FRONTEND_PID_FILE="${RUN_DIR}/frontend.pid"

BACKEND_PORT="${MERIDIAN_BACKEND_PORT:-8010}"
FRONTEND_PORT="${MERIDIAN_FRONTEND_PORT:-5175}"
BACKEND_LOG="${MERIDIAN_BACKEND_LOG:-/tmp/meridianflowai-backend.log}"
FRONTEND_LOG="${MERIDIAN_FRONTEND_LOG:-/tmp/meridianflowai-frontend.log}"

mkdir -p "${RUN_DIR}"

stop_if_running() {
    local pid_file="$1"
    local label="$2"
    if [[ -f "${pid_file}" ]]; then
        local pid
        pid="$(cat "${pid_file}" 2>/dev/null || true)"
        if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
            echo "♻️  Stopping existing ${label} (PID ${pid})..."
            kill "${pid}" 2>/dev/null || true
            sleep 1
        fi
        rm -f "${pid_file}"
    fi
}

stop_port_if_listening() {
    local port="$1"
    local label="$2"
    local pids
    pids="$(lsof -tiTCP:${port} -sTCP:LISTEN 2>/dev/null || true)"
    if [[ -n "${pids}" ]]; then
        echo "♻️  Releasing ${label} port ${port} (PID ${pids})..."
        kill ${pids} 2>/dev/null || true
        sleep 1
    fi
}

echo "🚀 Starting MeridianFlowAI..."

# Check if Postgres is running
if ! pgrep -x "postgres" > /dev/null; then
    echo "⚠️  PostgreSQL not running. Please open Postgres.app"
fi

# Check if Ollama is running
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "⚠️  Ollama not running. Please open Ollama.app"
fi

# Stop only this project's previously started processes
stop_if_running "${BACKEND_PID_FILE}" "Backend"
stop_if_running "${FRONTEND_PID_FILE}" "Frontend"
stop_port_if_listening "${BACKEND_PORT}" "Backend"
stop_port_if_listening "${FRONTEND_PORT}" "Frontend"

# Start Backend
echo "📦 Starting Backend..."
cd "${BACKEND_DIR}"
source venv/bin/activate
HUMAN_LOOP_API_URL="http://localhost:${BACKEND_PORT}/api/v1/human-loop" \
nohup uvicorn app.main:app --host 0.0.0.0 --port "${BACKEND_PORT}" --loop asyncio > "${BACKEND_LOG}" 2>&1 &
BACK_PID=$!
echo "${BACK_PID}" > "${BACKEND_PID_FILE}"
echo "   Backend PID: ${BACK_PID}"

# Start Frontend
echo "🌐 Starting Frontend..."
cd "${FRONTEND_DIR}"
VITE_API_PROXY_TARGET="http://localhost:${BACKEND_PORT}" \
nohup npm run dev -- --port "${FRONTEND_PORT}" > "${FRONTEND_LOG}" 2>&1 &
FRONT_PID=$!
echo "${FRONT_PID}" > "${FRONTEND_PID_FILE}"
echo "   Frontend PID: ${FRONT_PID}"

sleep 2
echo ""
echo "✅ All services started!"
echo ""
echo "   Frontend:  http://localhost:${FRONTEND_PORT}"
echo "   Backend:   http://localhost:${BACKEND_PORT}"
echo "   API Docs:  http://localhost:${BACKEND_PORT}/docs"
echo ""
echo "Logs:"
echo "   Backend:  tail -f ${BACKEND_LOG}"
echo "   Frontend: tail -f ${FRONTEND_LOG}"
