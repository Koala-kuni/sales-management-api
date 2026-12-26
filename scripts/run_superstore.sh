#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -f "$PROJECT_ROOT/.env.superstore" ]; then
  echo "Lỗi: Chưa có file .env.superstore. Hãy sao chép từ .env.superstore.example trước khi chạy." >&2
  exit 1
fi

export APP_ENV="superstore"
export ENV_FILE="$PROJECT_ROOT/.env.superstore"

if [ -x "$PROJECT_ROOT/.venv/bin/python" ]; then
  PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

echo "Đang khởi chạy Mây POS – Môi trường SUPERSTORE tại http://127.0.0.1:8001/ ..."
exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8001
