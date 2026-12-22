"""Kiểm tra dữ liệu đặt hàng và mô tả phản hồi đơn hàng."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.san_pham import MaDinhDanh, TON_KHO_TOI_DA


class ChiTietDonHangTaoMoi(BaseModel):
    """Người bán chỉ nhập mã sản phẩm và số lượng, không tự nhập giá."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ma_sp: MaDinhDanh
    so_luong: int = Field(strict=True, gt=0, le=TON_KHO_TOI_DA)


class DonHangTaoMoi(BaseModel):
    """Khách mua lẻ có thể bỏ qua mã khách hàng."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ma_dh: MaDinhDanh | None = None
    ma_kh: MaDinhDanh | None = None
    chi_tiet: list[ChiTietDonHangTaoMoi] = Field(min_length=1)


class ChiTietDonHangPhanHoi(BaseModel):
    """Giá bán của từng sản phẩm tại thời điểm lập đơn."""

    model_config = ConfigDict(from_attributes=True)

    ma_sp: str
    so_luong: int
    don_gia: int


class DonHangTomTat(BaseModel):
    """Thông tin chung của đơn hàng, tổng tiền tính bằng VNĐ."""

    model_config = ConfigDict(from_attributes=True)

    ma_dh: str
    ma_nv: str
    ma_kh: str | None
    ngay_dh: datetime
    thanh_tien: int
    trang_thai: str
    ngay_huy: datetime | None


class DonHangPhanHoi(DonHangTomTat):
    """Đơn hàng kèm các dòng sản phẩm đã gộp theo mã."""

    chi_tiet: list[ChiTietDonHangPhanHoi]
