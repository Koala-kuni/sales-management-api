"""Quản lý cấu hình môi trường ứng dụng (hỗ trợ độc lập hai môi trường Demo và Superstore)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_THU_MUC_GOC = Path(__file__).resolve().parents[2]


def xac_dinh_file_env() -> str:
    """Chọn file cấu hình theo biến ENV_FILE hoặc APP_ENV mà không ghi đè file .env gốc."""
    env_file_chi_dinh = os.getenv("ENV_FILE")
    if env_file_chi_dinh and env_file_chi_dinh.strip():
        return env_file_chi_dinh.strip()

    app_env = (os.getenv("APP_ENV") or "").strip().lower()
    if app_env == "superstore":
        duong_dan_superstore = _THU_MUC_GOC / ".env.superstore"
        if duong_dan_superstore.is_file():
            return str(duong_dan_superstore)
        return ".env.superstore"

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
    APP_ENV: Literal["demo", "superstore"] = "demo"
    SUPERSTORE_DATABASE_NAME: str = "sales_management_superstore"
    DEMO_URL: str = "http://127.0.0.1:8000/"
    SUPERSTORE_URL: str = "http://127.0.0.1:8001/"

    @field_validator("APP_ENV", mode="before")
    @classmethod
    def chuan_hoa_app_env(cls, gia_tri: object) -> str:
        if gia_tri is None:
            return "demo"
        chuan = str(gia_tri).strip().lower()
        if chuan not in ("demo", "superstore"):
            raise ValueError("APP_ENV chỉ chấp nhận 'demo' hoặc 'superstore'.")
        return chuan

    model_config = SettingsConfigDict(
        env_file=xac_dinh_file_env(),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
