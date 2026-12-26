"""Định nghĩa và kiểm tra dữ liệu đầu vào, đầu ra của API sản phẩm và tồn kho."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

# Giới hạn tương ứng với INTEGER và NUMERIC(18, 2) trong bảng san_pham.
TON_KHO_TOI_DA = 2_147_483_647
MaDinhDanh = Annotated[str, Field(min_length=1, max_length=20, pattern=r"^[^/\s]+$")]
TenSanPham = Annotated[str, Field(min_length=1, max_length=255)]
GiaBan = Annotated[int, Field(strict=True, gt=0, le=9_999_999_999_999_999)]


class _DuLieuSanPham(BaseModel):
    """Loại khoảng trắng ở hai đầu chuỗi và từ chối trường ngoài quy định."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SanPhamTaoMoi(_DuLieuSanPham):
    """Thông tin sản phẩm mới, giá bán tính bằng số nguyên VNĐ."""

    ma_sp: MaDinhDanh
    ten_sp: TenSanPham
    ma_loai_sp: MaDinhDanh
    ma_ncc: MaDinhDanh
    don_gia: GiaBan
    ton_kho: int = Field(default=0, strict=True, ge=0, le=TON_KHO_TOI_DA)
    dang_kinh_doanh: StrictBool = True


class SanPhamCapNhat(_DuLieuSanPham):
    """Chỉ sửa thông tin bán hàng. Mã sản phẩm và tồn kho được giữ nguyên."""

    ten_sp: TenSanPham | None = None
    ma_loai_sp: MaDinhDanh | None = None
    ma_ncc: MaDinhDanh | None = None
    don_gia: GiaBan | None = None
    dang_kinh_doanh: StrictBool | None = None

    @model_validator(mode="after")
    def kiem_tra_thay_doi(self) -> "SanPhamCapNhat":
        """Từ chối yêu cầu rỗng hoặc gán null cho thuộc tính bắt buộc."""
        if not self.model_fields_set:
            raise ValueError("Cần cung cấp ít nhất một trường để cập nhật.")
        for ten_cot, gia_tri in self.model_dump(exclude_unset=True).items():
            if gia_tri is None:
                raise ValueError(f"{ten_cot} không được để trống.")
        return self


class NhapKhoYeuCau(_DuLieuSanPham):
    """Số lượng nhập thêm phải là số nguyên dương, có thể kèm ghi chú tùy chọn."""

    so_luong: int = Field(strict=True, gt=0, le=TON_KHO_TOI_DA)
    ghi_chu: str | None = Field(default=None, max_length=255)


class SanPhamPhanHoi(BaseModel):
    """Thông tin sản phẩm và số lượng hiện có trong kho."""

    model_config = ConfigDict(from_attributes=True)

    ma_sp: str
    ten_sp: str
    ma_loai_sp: str
    ma_ncc: str
    don_gia: int
    ton_kho: int
    dang_kinh_doanh: bool
