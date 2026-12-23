"""Định nghĩa và kiểm tra dữ liệu đầu vào, đầu ra của API quản lý nhà cung cấp."""

import re

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator


class _DuLieuNhaCungCap(BaseModel):
    """Các trường và quy tắc kiểm tra dùng chung khi tạo và cập nhật nhà cung cấp."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: str | None = Field(default=None, max_length=100, examples=["lienhe@example.com"])
    sdt: str | None = Field(default=None, max_length=15, examples=["0900000001"])
    dia_chi: str | None = Field(default=None, max_length=255, examples=["TP. Hồ Chí Minh"])

    @field_validator("email", "sdt", "dia_chi")
    @classmethod
    def chuan_hoa_lien_he(cls, gia_tri: str | None) -> str | None:
        """Chuyển thông tin liên hệ rỗng thành None."""
        return gia_tri or None

    @field_validator("sdt")
    @classmethod
    def kiem_tra_sdt(cls, gia_tri: str | None) -> str | None:
        """Kiểm tra số điện thoại gồm 10 hoặc 11 chữ số và bắt đầu bằng 0."""
        if gia_tri and not re.fullmatch(r"0[0-9]{9,10}", gia_tri):
            raise ValueError("Số điện thoại phải gồm 10 hoặc 11 chữ số và bắt đầu bằng 0.")
        return gia_tri

    @field_validator("email")
    @classmethod
    def kiem_tra_email(cls, gia_tri: str | None) -> str | None:
        """Kiểm tra định dạng email nếu có nhập."""
        if gia_tri and not re.fullmatch(r"[\w.%+-]+@[\w.-]+\.[a-zA-Z]{2,}", gia_tri):
            raise ValueError("Email không đúng định dạng.")
        return gia_tri


class NhaCungCapTaoMoi(_DuLieuNhaCungCap):
    """Dữ liệu đầu vào khi thêm mới nhà cung cấp."""

    ma_ncc: str = Field(
        ..., min_length=1, max_length=20, pattern=r"^[^/\s]+$", examples=["NCC001"]
    )
    ten_ncc: str = Field(..., min_length=1, max_length=150, examples=["Nội thất Việt"])
    dang_hop_tac: StrictBool = Field(default=True)


class NhaCungCapCapNhat(_DuLieuNhaCungCap):
    """Chỉ sửa trường được gửi. Các trường liên hệ cho phép xóa bằng null."""

    ten_ncc: str | None = Field(
        default=None, min_length=1, max_length=150, examples=["Nội thất Việt"]
    )
    dang_hop_tac: StrictBool | None = Field(default=None, examples=[False])

    @model_validator(mode="after")
    def kiem_tra_thay_doi(self) -> "NhaCungCapCapNhat":
        """Từ chối yêu cầu rỗng và giá trị null cho tên hoặc trạng thái hợp tác."""
        if not self.model_fields_set:
            raise ValueError("Cần cung cấp ít nhất một trường để cập nhật.")
        if "ten_ncc" in self.model_fields_set and self.ten_ncc is None:
            raise ValueError("ten_ncc không được để trống.")
        if "dang_hop_tac" in self.model_fields_set and self.dang_hop_tac is None:
            raise ValueError("dang_hop_tac không được để trống.")
        return self


class NhaCungCapPhanHoi(BaseModel):
    """Thông tin nhà cung cấp trả về dưới dạng JSON."""

    model_config = ConfigDict(from_attributes=True)

    ma_ncc: str
    ten_ncc: str
    email: str | None
    sdt: str | None
    dia_chi: str | None
    dang_hop_tac: bool


class XoaNhaCungCapPhanHoi(BaseModel):
    """Thông báo xác nhận sau khi xóa nhà cung cấp thành công."""

    thong_bao: str
    ma_ncc: str
