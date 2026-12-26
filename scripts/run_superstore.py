"""Khởi chạy máy chủ FastAPI môi trường SUPERSTORE (mặc định http://127.0.0.1:8001, đọc .env.superstore)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))


def main() -> None:
    duong_dan_env = THU_MUC_GOC / ".env.superstore"
    if not duong_dan_env.is_file():
        raise SystemExit(
            "Lỗi: Chưa tìm thấy file .env.superstore. "
            "Vui lòng sao chép .env.superstore.example thành .env.superstore và cấu hình PostgreSQL Local."
        )
    os.environ["APP_ENV"] = "superstore"
    os.environ["ENV_FILE"] = str(duong_dan_env)
    uvicorn.run("app.main:app", host="127.0.0.1", port=8001, reload=False)


if __name__ == "__main__":
    main()
