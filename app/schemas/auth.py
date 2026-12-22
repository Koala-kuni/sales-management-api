"""Schemas Pydantic (lớp View JSON) cho chức năng xác thực tài khoản."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DangKyTaiKhoanYeuCau(BaseModel):
    """Dữ liệu đầu vào khi Admin tạo tài khoản đăng nhập cho nhân viên."""

    ma_tk: str = Field(..., min_length=3, max_length=20, examples=["TK003"])
    ten_dang_nhap: str = Field(..., min_length=6, max_length=24, examples=["staff_02"])
    mat_khau: str = Field(..., min_length=6, max_length=24, examples=["Staff@123"])
    vai_tro: Literal["ADMIN", "STAFF"] = Field(default="STAFF")
    ma_nv: str = Field(..., min_length=3, max_length=20, examples=["NV003"])

    @field_validator("ten_dang_nhap")
    @classmethod
    def kiem_tra_ten_dang_nhap(cls, gia_tri: str) -> str:
        """Kiểm tra tên đăng nhập theo RegEx: không khoảng trắng, không ký tự đặc biệt cấm."""
        if " " in gia_tri or re.search(r"[!@#$%^&*()\-=+]", gia_tri):
            raise ValueError(
                "Tên đăng nhập không được chứa khoảng trắng hoặc ký tự đặc biệt (!@#$%^&*()-=+)."
            )
        return gia_tri

    @field_validator("mat_khau")
    @classmethod
    def kiem_tra_do_manh_mat_khau(cls, gia_tri: str) -> str:
        """Kiểm tra mật khẩu phải có chữ thường, chữ hoa, chữ số và ký tự đặc biệt ($#@!)."""
        if not re.search(r"[a-z]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ cái thường [a-z].")
        if not re.search(r"[A-Z]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ cái hoa [A-Z].")
        if not re.search(r"[0-9]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ số [0-9].")
        if not re.search(r"[$#@!]", gia_tri):
            raise ValueError("Mật khẩu phải chứa ít nhất 1 ký tự đặc biệt trong [$#@!].")
        return gia_tri


class DangNhapYeuCau(BaseModel):
    """Dữ liệu đầu vào khi người dùng đăng nhập hệ thống."""

    ten_dang_nhap: str = Field(..., examples=["admin_01"])
    mat_khau: str = Field(..., examples=["Admin@123"])


class TaiKhoanPhanHoi(BaseModel):
    """Thông tin tài khoản trả về cho client (ẩn hoàn toàn mật khẩu và chuỗi băm)."""

    model_config = ConfigDict(from_attributes=True)

    ma_tk: str
    ten_dang_nhap: str
    vai_tro: str
    dang_hoat_dong: bool
    ma_nv: str
    ho_ten: str
    chuc_vu: str
    ngay_tao: datetime


class DangNhapPhanHoi(BaseModel):
    """Phản hồi khi đăng nhập thành công, gồm JWT token và thông tin tài khoản."""

    access_token: str
    token_type: str = "bearer"
    tai_khoan: TaiKhoanPhanHoi