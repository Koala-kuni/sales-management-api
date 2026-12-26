#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -f "$PROJECT_ROOT/.env" ]; then
  echo "Lỗi: Chưa có file .env. Hãy sao chép từ .env.example trước khi chạy." >&2
  exit 1
fi

PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="python3"
fi

echo "Đang khởi chạy Hệ thống Quản lý Bán hàng & Mây POS tại http://127.0.0.1:8000/ ..."
exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
