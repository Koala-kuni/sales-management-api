"""Định nghĩa schema Pydantic cho Báo cáo kho (Xuất - Nhập - Tồn, Nhật ký và Hàng dưới ngưỡng)."""

from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.kho import LichSuKhoPhanHoi
from app.schemas.san_pham import SanPhamPhanHoi


class DongXuatNhapTonPhanHoi(BaseModel):
    """Một dòng sản phẩm trong bảng tổng hợp Xuất - Nhập - Tồn theo kỳ."""

    ma_sp: str
    ten_sp: str
    ma_loai_sp: str
    ten_loai_sp: str
    ton_dau: int
    nhap: int
    xuat_ban: int
    hoan_huy: int
    dieu_chinh: int
    ton_cuoi: int


class TongHopXuatNhapTonPhanHoi(BaseModel):
    """Dòng tổng cộng của bảng Xuất - Nhập - Tồn."""

    ton_dau: int
    nhap: int
    xuat_ban: int
    hoan_huy: int
    dieu_chinh: int
    ton_cuoi: int


class BaoCaoKhoPhanHoi(BaseModel):
    """Báo cáo kho đầy đủ (dùng chung cho cả API JSON và xuất Excel 3 sheet)."""

    tu_ngay: date | None
    den_ngay: date | None
    ds_ma_sp: list[str] | None
    nguong_ton_thap: int
    moc_du_lieu_som_nhat: datetime
    xuat_nhap_ton: list[DongXuatNhapTonPhanHoi]
    tong_hop: TongHopXuatNhapTonPhanHoi
    nhat_ky_chi_tiet: list[LichSuKhoPhanHoi]
    hang_duoi_nguong: list[SanPhamPhanHoi]
