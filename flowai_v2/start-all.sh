#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${SCRIPT_DIR}/backend"
FRONTEND_DIR="${SCRIPT_DIR}/frontend"
RUN_DIR="${SCRIPT_DIR}/.run"
BACKEND_PID_FILE="${RUN_DIR}/backend.pid"
FRONTEND_PID_FILE="${RUN_DIR}/frontend.pid"

BACKEND_PORT="${FLOWAI_V2_BACKEND_PORT:-8110}"
BACKEND_HOST="${FLOWAI_V2_BACKEND_HOST:-127.0.0.1}"
BACKEND_LOG="${FLOWAI_V2_BACKEND_LOG:-/tmp/flowai-v2-backend.log}"
FRONTEND_PORT="${FLOWAI_V2_FRONTEND_PORT:-5176}"
FRONTEND_HOST="${FLOWAI_V2_FRONTEND_HOST:-127.0.0.1}"
FRONTEND_LOG="${FLOWAI_V2_FRONTEND_LOG:-/tmp/flowai-v2-frontend.log}"

mkdir -p "${RUN_DIR}"

stop_if_running() {
  local pid_file="$1"
  if [[ -f "${pid_file}" ]]; then
    local pid
    pid="$(cat "${pid_file}" 2>/dev/null || true)"
    if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
      echo "Stopping existing flowai_v2 backend (PID ${pid})..."
      kill "${pid}" 2>/dev/null || true
      sleep 1
    fi
    rm -f "${pid_file}"
  fi
}

stop_port_if_listening() {
  local port="$1"
  local pids
  pids="$(lsof -tiTCP:${port} -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${pids}" ]]; then
    echo "Releasing flowai_v2 backend port ${port} (PID ${pids})..."
    kill ${pids} 2>/dev/null || true
    sleep 1
  fi
}

echo "Starting flowai_v2 backend..."
stop_if_running "${BACKEND_PID_FILE}"
stop_if_running "${FRONTEND_PID_FILE}"
stop_port_if_listening "${BACKEND_PORT}"
stop_port_if_listening "${FRONTEND_PORT}"

cd "${BACKEND_DIR}"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
source .venv/bin/activate

if ! python -c "import uvicorn, fastapi" >/dev/null 2>&1; then
  echo "Installing backend dependencies for flowai_v2..."
  pip install -r requirements.txt >/dev/null 2>&1
fi

if [[ ! -x ".venv/bin/uvicorn" ]]; then
  echo "flowai_v2 backend virtualenv is missing uvicorn after dependency install."
  exit 1
fi

UVICORN_BIN=".venv/bin/uvicorn"

nohup "${UVICORN_BIN}" app.main:app --host "${BACKEND_HOST}" --port "${BACKEND_PORT}" --loop asyncio > "${BACKEND_LOG}" 2>&1 &
BACK_PID=$!
echo "${BACK_PID}" > "${BACKEND_PID_FILE}"

if [[ -d "${FRONTEND_DIR}" ]]; then
  cd "${FRONTEND_DIR}"
  nohup python3 -m http.server "${FRONTEND_PORT}" --bind "${FRONTEND_HOST}" > "${FRONTEND_LOG}" 2>&1 &
  FRONT_PID=$!
  echo "${FRONT_PID}" > "${FRONTEND_PID_FILE}"
fi

wait_for_backend() {
  local health_url="http://${BACKEND_HOST}:${BACKEND_PORT}/health"
  for _ in {1..30}; do
    if curl -fsS "${health_url}" >/dev/null 2>&1; then
      return 0
    fi
    if ! kill -0 "${BACK_PID}" 2>/dev/null; then
      return 1
    fi
    sleep 1
  done
  return 1
}

if ! wait_for_backend; then
  echo "flowai_v2 backend failed to start. See ${BACKEND_LOG}:"
  tail -n 120 "${BACKEND_LOG}" || true
  rm -f "${BACKEND_PID_FILE}"
  exit 1
fi

echo "flowai_v2 backend started"
echo "Backend:   http://${BACKEND_HOST}:${BACKEND_PORT}"
echo "API Docs:  http://${BACKEND_HOST}:${BACKEND_PORT}/docs"
echo "Frontend:  http://${FRONTEND_HOST}:${FRONTEND_PORT}"
echo "Log file:  ${BACKEND_LOG}"
