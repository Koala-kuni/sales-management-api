"""Định nghĩa và kiểm tra dữ liệu đầu vào, đầu ra của API quản lý loại sản phẩm."""

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _DuLieuLoaiSP(BaseModel):
    """Các trường và quy tắc kiểm tra dùng chung khi tạo và cập nhật loại sản phẩm."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mo_ta: str | None = Field(default=None, max_length=255, examples=["Bàn, ghế và tủ"])

    @field_validator("mo_ta")
    @classmethod
    def chuan_hoa_mo_ta(cls, gia_tri: str | None) -> str | None:
        """Chuyển mô tả rỗng thành None."""
        return gia_tri or None

    @field_validator("ten_loai_sp", check_fields=False)
    @classmethod
    def chuan_hoa_ten(cls, gia_tri: str | None) -> str:
        """Kiểm tra tên loại và gộp các khoảng trắng liên tiếp."""
        if not gia_tri:
            raise ValueError("Tên loại sản phẩm không được để trống.")
        return " ".join(gia_tri.split())


class LoaiSPTaoMoi(_DuLieuLoaiSP):
    """Dữ liệu đầu vào khi thêm mới loại sản phẩm."""

    ma_loai_sp: str = Field(
        ..., min_length=1, max_length=20, pattern=r"^[^/\s]+$", examples=["LSP001"]
    )
    ten_loai_sp: str = Field(..., min_length=1, max_length=100, examples=["Nội thất"])


class LoaiSPCapNhat(_DuLieuLoaiSP):
    """Chỉ gửi trường muốn sửa. Gửi mo_ta bằng null để bỏ mô tả."""

    ten_loai_sp: str | None = Field(
        default=None, min_length=1, max_length=100, examples=["Nội thất văn phòng"]
    )

    @model_validator(mode="after")
    def kiem_tra_thay_doi(self) -> "LoaiSPCapNhat":
        """Yêu cầu ít nhất một trường cập nhật."""
        if not self.model_fields_set:
            raise ValueError("Cần cung cấp ít nhất một trường để cập nhật.")
        return self


class LoaiSPPhanHoi(BaseModel):
    """Thông tin loại sản phẩm trả về dưới dạng JSON."""

    model_config = ConfigDict(from_attributes=True)

    ma_loai_sp: str
    ten_loai_sp: str
    mo_ta: str | None


class XoaLoaiSPPhanHoi(BaseModel):
    """Thông báo xác nhận sau khi xóa loại sản phẩm thành công."""

    thong_bao: str
    ma_loai_sp: str
