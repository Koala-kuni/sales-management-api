"""Schemas Pydantic (lớp View JSON) cho chức năng quản lý nhân viên."""

import re
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _kiem_tra_email(gia_tri: str | None) -> str | None:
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


def _kiem_tra_sdt(gia_tri: str | None) -> str | None:
    """Kiểm tra định dạng số điện thoại Việt Nam (10-11 chữ số, bắt đầu bằng 0)."""
    if gia_tri is None:
        return None
    gia_tri = gia_tri.strip()
    if not gia_tri:
        return None
    if not re.match(r"^0[0-9]{9,10}$", gia_tri):
        raise ValueError("Số điện thoại phải gồm 10 hoặc 11 chữ số và bắt đầu bằng số 0.")
    return gia_tri


class NhanVienTaoMoi(BaseModel):
    """Dữ liệu đầu vào khi Admin thêm mới một nhân viên."""

    ma_nv: str = Field(..., min_length=3, max_length=20, examples=["NV004"])
    ho_ten: str = Field(..., min_length=2, max_length=100, examples=["Phạm Thu Hà"])
    email: str | None = Field(default=None, max_length=100, examples=["ha.pt@superstore.vn"])
    sdt: str | None = Field(default=None, max_length=15, examples=["0901000004"])
    chuc_vu: str = Field(default="Nhân viên bán hàng", min_length=2, max_length=50)
    luong_cb: Decimal = Field(default=Decimal("0"), ge=0, examples=[9500000])

    @field_validator("email")
    @classmethod
    def validate_email(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_email(gia_tri)

    @field_validator("sdt")
    @classmethod
    def validate_sdt(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_sdt(gia_tri)


class NhanVienCapNhat(BaseModel):
    """Dữ liệu đầu vào khi Admin cập nhật thông tin nhân viên (chỉ gửi trường cần sửa)."""

    ho_ten: str | None = Field(default=None, min_length=2, max_length=100)
    email: str | None = Field(default=None, max_length=100)
    sdt: str | None = Field(default=None, max_length=15)
    chuc_vu: str | None = Field(default=None, min_length=2, max_length=50)
    luong_cb: Decimal | None = Field(default=None, ge=0)
    dang_lam_viec: bool | None = Field(default=None)

    @field_validator("ho_ten", "chuc_vu")
    @classmethod
    def validate_chuoi_bat_buoc(cls, gia_tri: str | None) -> str:
        if gia_tri is None:
            raise ValueError("Trường này không được để null.")
        gia_tri_sach = gia_tri.strip()
        if len(gia_tri_sach) < 2:
            raise ValueError("Giá trị phải có ít nhất 2 ký tự.")
        return gia_tri_sach

    @field_validator("luong_cb", "dang_lam_viec")
    @classmethod
    def validate_khong_null(cls, gia_tri: Decimal | bool | None) -> Decimal | bool:
        if gia_tri is None:
            raise ValueError("Trường này không được để null.")
        return gia_tri

    @field_validator("email")
    @classmethod
    def validate_email(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_email(gia_tri)

    @field_validator("sdt")
    @classmethod
    def validate_sdt(cls, gia_tri: str | None) -> str | None:
        return _kiem_tra_sdt(gia_tri)


class NhanVienPhanHoi(BaseModel):
    """Thông tin nhân viên trả về dưới dạng JSON."""

    model_config = ConfigDict(from_attributes=True)

    ma_nv: str
    ho_ten: str
    email: str | None
    sdt: str | None
    chuc_vu: str
    luong_cb: Decimal
    dang_lam_viec: bool
    da_co_tai_khoan: bool