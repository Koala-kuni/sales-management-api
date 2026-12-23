"""Định nghĩa dữ liệu phản hồi JSON cho các API Báo cáo & Thống kê."""

from datetime import date

from pydantic import BaseModel


class DoanhThuTheoKyPhanHoi(BaseModel):
    """Doanh thu và số đơn hoàn thành trong từng kỳ (ngày, tháng hoặc năm)."""

    ky: str
    so_don_hoan_thanh: int
    doanh_thu: int


class BaoCaoDoanhThuPhanHoi(BaseModel):
    """Báo cáo tổng quan doanh thu kèm chi tiết phân rã theo kỳ."""

    tu_ngay: date | None
    den_ngay: date | None
    nhom_theo: str
    tong_doanh_thu: int
    so_don_hoan_thanh: int
    so_don_da_huy: int
    gia_tri_trung_binh_don: int
    chi_tiet_theo_ky: list[DoanhThuTheoKyPhanHoi]


class HieuSuatNhanVienPhanHoi(BaseModel):
    """Thống kê số đơn hoàn thành và doanh thu của từng nhân viên."""

    ma_nv: str
    ho_ten: str
    chuc_vu: str
    dang_lam_viec: bool
    so_don_hoan_thanh: int
    tong_doanh_thu: int
    gia_tri_trung_binh_don: int


class SanPhamBanChayPhanHoi(BaseModel):
    """Thông tin một sản phẩm trong bảng xếp hạng bán chạy."""

    ma_sp: str
    ten_sp: str
    ma_loai_sp: str
    ten_loai_sp: str
    tong_so_luong_ban: int
    tong_doanh_thu: int
    ton_kho_hien_tai: int


class DoanhThuLoaiSPPhanHoi(BaseModel):
    """Thống kê doanh thu và sản lượng bán theo từng loại sản phẩm."""

    ma_loai_sp: str
    ten_loai_sp: str
    so_don_hang: int
    tong_so_luong_ban: int
    tong_doanh_thu: int