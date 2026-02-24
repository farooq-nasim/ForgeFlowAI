#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"
source venv/bin/activate
BACKEND_PORT="${MERIDIAN_BACKEND_PORT:-8010}"
HUMAN_LOOP_API_URL="${HUMAN_LOOP_API_URL:-http://localhost:${BACKEND_PORT}/api/v1/human-loop}"
export HUMAN_LOOP_API_URL
exec uvicorn app.main:app --host 0.0.0.0 --port "${BACKEND_PORT}" --loop asyncio
