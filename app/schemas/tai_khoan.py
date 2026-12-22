"""Schemas Pydantic cho quản trị tài khoản (phân quyền, khóa/mở, đặt lại mật khẩu)."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CapNhatVaiTroYeuCau(BaseModel):
    """Dữ liệu đầu vào khi Admin thay đổi vai trò của tài khoản."""

    vai_tro: Literal["ADMIN", "STAFF"]


class CapNhatTrangThaiTaiKhoanYeuCau(BaseModel):
    """Dữ liệu đầu vào khi Admin khóa hoặc mở khóa tài khoản."""

    dang_hoat_dong: bool


class DatLaiMatKhauYeuCau(BaseModel):
    """Dữ liệu đầu vào khi Admin đặt lại mật khẩu mới cho tài khoản."""

    mat_khau_moi: str = Field(..., min_length=6, max_length=24, examples=["NewPass@123"])

    @field_validator("mat_khau_moi")
    @classmethod
    def kiem_tra_do_manh_mat_khau(cls, gia_tri: str) -> str:
        """Kiểm tra mật khẩu mới thỏa điều kiện chữ thường, hoa, số và ký tự đặc biệt."""
        if not re.search(r"[a-z]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ cái thường [a-z].")
        if not re.search(r"[A-Z]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ cái hoa [A-Z].")
        if not re.search(r"[0-9]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ số [0-9].")
        if not re.search(r"[$#@!]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 ký tự đặc biệt trong [$#@!].")
        return gia_tri