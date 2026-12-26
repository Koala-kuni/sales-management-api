"""Quản lý cấu hình môi trường ứng dụng từ một file .env duy nhất (PostgreSQL Local)."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_THU_MUC_GOC = Path(__file__).resolve().parents[2]


def xac_dinh_file_env() -> str:
    """Ưu tiên biến ENV_FILE (khi cần kiểm thử), mặc định đọc file .env tại thư mục gốc dự án."""
    env_file_chi_dinh = os.getenv("ENV_FILE")
    if env_file_chi_dinh and env_file_chi_dinh.strip():
        return env_file_chi_dinh.strip()

    duong_dan_mac_dinh = _THU_MUC_GOC / ".env"
    if duong_dan_mac_dinh.is_file():
        return str(duong_dan_mac_dinh)
    return ".env"


class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    APP_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    # Tùy chọn ràng buộc tên database PostgreSQL Local được phép chạy Import Superstore
    SUPERSTORE_DATABASE_NAME: str | None = None

    model_config = SettingsConfigDict(
        env_file=xac_dinh_file_env(),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
