#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

export APP_ENV="demo"
export ENV_FILE="$PROJECT_ROOT/.env"

if [ -x "$PROJECT_ROOT/.venv/bin/python" ]; then
  PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

echo "Đang khởi chạy Mây POS – Môi trường DEMO tại http://127.0.0.1:8000/ ..."
exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
