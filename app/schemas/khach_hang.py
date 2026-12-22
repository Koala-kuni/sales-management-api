"""Schemas Pydantic (lớp View JSON) cho chức năng quản lý khách hàng."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _kiem_tra_email_kh(gia_tri: str | None) -> str | None:
    """Kiểm tra định dạng email bằng RegEx nếu người dùng có nhập."""
    if gia_tri is None:
        return None
    gia_tri = gia_tri.strip()
    if not gia_tri:
        return None
    mau_email = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    if not re.match(mau_email, gia_tri):
        raise ValueError("Địa chỉ email không đúng định dạng.")
    return gia_tri


def _kiem_tra_sdt_kh(gia_tri: str | None) -> str | None:
    """Kiểm tra số điện thoại Việt Nam (10-11 chữ số, bắt đầu bằng 0)."""
    if gia_tri is None:
        return None
    gia_tri = gia_tri.strip()
    if not gia_tri:
        return None
    if not re.match(r"^0[0-9]{9,10}$", gia_tri):
        raise ValueError("Số điện thoại phải gồm 10 hoặc 11 chữ số và bắt đầu bằng số 0.")
    return gia_tri


class KhachHangTaoMoi(BaseModel):
    """Dữ liệu đầu vào khi thêm mới khách hàng."""

    ma_kh: str = Field(..., min_length=3, max_length=20, examples=["KH003"])
    ho_ten: str = Field(..., min_length=2, max_length=100, examples=["Võ Minh Khoa"])
    sdt: str | None = Field(default=None, max_length=15, examples=["0987654321"])
    email: str | None = Field(default=None, max_length=100, examples=["khoa.vm@gmail.com"])
    dia_chi: str | None = Field(
        default=None, max_length=255, examples=["Quận 1, TP. Hồ Chí Minh"]
    )

    @field_validator("email")
    @classmethod
    def validate_email(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_email_kh(gia_tri)

    @field_validator("sdt")
    @classmethod
    def validate_sdt(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_sdt_kh(gia_tri)


class KhachHangCapNhat(BaseModel):
    """Dữ liệu đầu vào khi cập nhật thông tin khách hàng (chỉ gửi trường cần sửa)."""

    ho_ten: str | None = Field(default=None, min_length=2, max_length=100)
    sdt: str | None = Field(default=None, max_length=15)
    email: str | None = Field(default=None, max_length=100)
    dia_chi: str | None = Field(default=None, max_length=255)

    @field_validator("ho_ten")
    @classmethod
    def validate_ho_ten(cls, gia_tri: str | None) -> str:
        if gia_tri is None:
            raise ValueError("Họ tên khách hàng không được để null.")
        gia_tri_sach = gia_tri.strip()
        if len(gia_tri_sach) < 2:
            raise ValueError("Họ tên khách hàng phải có ít nhất 2 ký tự.")
        return gia_tri_sach

    @field_validator("email")
    @classmethod
    def validate_email(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_email_kh(gia_tri)

    @field_validator("sdt")
    @classmethod
    def validate_sdt(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_sdt_kh(gia_tri)


class KhachHangPhanHoi(BaseModel):
    """Thông tin khách hàng trả về dưới dạng JSON."""

    model_config = ConfigDict(from_attributes=True)

    ma_kh: str
    ho_ten: str
    sdt: str | None
    email: str | None
    dia_chi: str | None
    ngay_tao: datetime


class XoaKhachHangPhanHoi(BaseModel):
    """Thông báo xác nhận sau khi xóa khách hàng thành công."""

    thong_bao: str
    ma_kh: str