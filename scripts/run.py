"""Khởi chạy máy chủ FastAPI duy nhất tại http://127.0.0.1:8000 (đọc cấu hình từ .env)."""

from __future__ import annotations

import sys
from pathlib import Path

import uvicorn

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))


def main() -> None:
    duong_dan_env = THU_MUC_GOC / ".env"
    if not duong_dan_env.is_file():
        raise SystemExit(
            "Lỗi: Chưa tìm thấy file .env. "
            "Vui lòng sao chép .env.example thành .env và cấu hình PostgreSQL Local."
        )
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
