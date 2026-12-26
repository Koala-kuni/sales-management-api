"""Khởi chạy máy chủ FastAPI môi trường DEMO (mặc định http://127.0.0.1:8000, đọc .env)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))


def main() -> None:
    os.environ["APP_ENV"] = "demo"
    os.environ["ENV_FILE"] = str(THU_MUC_GOC / ".env")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
