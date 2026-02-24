#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="${1:-/Users/fnasim/AgenticFlow/MeridianFlowAI}"
BACKEND_DIR="$ROOT_DIR/flowai_v2/backend"

if [[ ! -d "$BACKEND_DIR" ]]; then
  echo "[ERROR] Backend directory not found: $BACKEND_DIR"
  exit 1
fi

cd "$BACKEND_DIR"

echo "[INFO] Running reliability baseline gates in $BACKEND_DIR"

if [[ -x ".venv/bin/python" ]]; then
  PY=".venv/bin/python"
else
  PY="python3"
fi

echo "[INFO] Using python: $PY"

if ! "$PY" -c "import pytest" >/dev/null 2>&1; then
  echo "[ERROR] pytest is not installed in the selected environment"
  echo "[HINT] Install test dependencies in flowai_v2/backend (for example: $PY -m pip install pytest)"
  exit 2
fi

echo "[STEP] Pytest"
"$PY" -m pytest -q

if command -v ruff >/dev/null 2>&1; then
  echo "[STEP] Ruff"
  ruff check app tests
else
  echo "[WARN] Ruff not found; skipping lint gate"
fi

if command -v mypy >/dev/null 2>&1; then
  echo "[STEP] Mypy"
  mypy app
else
  echo "[WARN] Mypy not found; skipping type gate"
fi

echo "[STEP] Compile check critical agent"
"$PY" -m py_compile app/agents/ingest_agent.py

echo "[OK] Reliability baseline gates passed"
