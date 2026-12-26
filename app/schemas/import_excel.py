"""Định nghĩa schema Pydantic cho chức năng nhập dữ liệu từ file Excel."""

from datetime import date, datetime, time
from decimal import Decimal
import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.lo_import import LoaiImportExcel, TrangThaiLoImport
from app.schemas.kho import LichSuKhoPhanHoi


def chuan_hoa_gia_tri_loi_json(gia_tri: Any) -> Any:
    """Chuẩn hóa an toàn các kiểu dữ liệu Excel (datetime, date, time, Decimal...) sang dạng JSON."""
    if gia_tri is None or isinstance(gia_tri, (bool, int, str)):
        return gia_tri
    if isinstance(gia_tri, float):
        if math.isnan(gia_tri) or math.isinf(gia_tri):
            return str(gia_tri)
        return gia_tri
    if isinstance(gia_tri, (datetime, date, time)):
        return gia_tri.isoformat()
    if isinstance(gia_tri, Decimal):
        return str(gia_tri)
    if isinstance(gia_tri, bytes):
        return gia_tri.decode("utf-8", errors="replace")
    return str(gia_tri)


class LoiDongExcel(BaseModel):
    """Mô tả chi tiết một lỗi dữ liệu theo đúng dòng, cột và nguyên nhân."""

    dong: int
    cot: str
    gia_tri: Any = None
    nguyen_nhan: str

    @field_validator("gia_tri", mode="before")
    @classmethod
    def chuan_hoa_gia_tri(cls, v: Any) -> Any:
        """Đảm bảo giá trị lỗi luôn tuần tự hóa JSON an toàn mà không biến lỗi thành dữ liệu hợp lệ."""
        return chuan_hoa_gia_tri_loi_json(v)


class XemTruocImportPhanHoi(BaseModel):
    """Phản hồi khi upload và kiểm tra thành công một file Excel ở bước xem trước."""

    ma_lo: str
    loai_import: LoaiImportExcel
    trang_thai: TrangThaiLoImport
    ten_file: str
    ma_bam_file: str
    ma_phien_preview: str
    tong_so_dong: int
    so_dong_hop_le: int
    so_dong_loi: int
    du_lieu_xem_truoc: list[dict[str, Any]]
    thong_bao: str


class XacNhanImportYeuCau(BaseModel):
    """Dữ liệu xác nhận đúng phiên xem trước mới nhất bằng mã băm file và mã phiên preview."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ma_bam_file: str = Field(min_length=64, max_length=64)
    ma_phien_preview: str = Field(min_length=1, max_length=36)


class LoImportTomTatPhanHoi(BaseModel):
    """Thông tin tóm tắt của một lô import khi tra cứu danh sách."""

    ma_lo: str
    loai_import: LoaiImportExcel
    trang_thai: TrangThaiLoImport
    ten_file: str
    ma_bam_file: str
    ma_phien_preview: str | None = None
    ma_nv: str
    ngay_tao: datetime
    ngay_xac_nhan: datetime | None
    tong_so_dong: int
    so_dong_hop_le: int
    so_dong_loi: int


class LoImportChiTietPhanHoi(LoImportTomTatPhanHoi):
    """Thông tin chi tiết một lô import kèm kết quả thực thi, lỗi và nhật ký kho liên quan."""

    du_lieu_xem_truoc: list[dict[str, Any]] = Field(default_factory=list)
    danh_sach_loi: list[LoiDongExcel] = Field(default_factory=list)
    ket_qua_thuc_thi: list[dict[str, Any]] = Field(default_factory=list)
    giao_dich_kho: list[LichSuKhoPhanHoi] = Field(default_factory=list)


class LoiSuperstore(BaseModel):
    """Mô tả chi tiết một lỗi kiểm tra dữ liệu trong workbook Dataset Superstore."""

    sheet: str
    dong: int | None = None
    cot: str = ""
    gia_tri: Any = None
    nguyen_nhan: str

    @field_validator("gia_tri", mode="before")
    @classmethod
    def chuan_hoa_gia_tri(cls, v: Any) -> Any:
        return chuan_hoa_gia_tri_loi_json(v)


class ThongKeSuperstore(BaseModel):
    """Tổng hợp số lượng bản ghi và chỉ số kinh doanh tính trực tiếp từ Dataset Superstore."""

    nhan_vien: int = 0
    tai_khoan: int = 0
    khach_hang: int = 0
    loai_san_pham: int = 0
    nha_cung_cap: int = 0
    san_pham: int = 0
    don_hang: int = 0
    chi_tiet_don_hang: int = 0
    ton_dau: int = 0
    tong_ton_kho: int = 0
    tong_doanh_thu: int = 0
    ngay_bat_dau: str | None = None
    ngay_ket_thuc: str | None = None
    ty_gia_vnd: int = 26_000


class XemTruocSuperstorePhanHoi(BaseModel):
    """Phản hồi khi kiểm tra và xem trước workbook Dataset Superstore."""

    ma_lo: str
    loai_import: LoaiImportExcel
    trang_thai: TrangThaiLoImport
    ten_file: str
    ma_bam_file: str
    ma_phien_preview: str
    hop_le: bool
    co_the_xac_nhan: bool
    thong_ke: ThongKeSuperstore
    tong_so_loi: int = 0
    tong_so_canh_bao: int = 0
    danh_sach_loi: list[LoiSuperstore] = Field(default_factory=list)
    danh_sach_canh_bao: list[str] = Field(default_factory=list)
    du_lieu_mau: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    thong_bao: str


class KetQuaImportSuperstorePhanHoi(BaseModel):
    """Phản hồi sau khi xác nhận nạp trọn vẹn Dataset Superstore thành công."""

    ma_lo: str
    loai_import: LoaiImportExcel
    trang_thai: TrangThaiLoImport
    ten_file: str
    ma_bam_file: str
    ma_phien_preview: str
    ngay_xac_nhan: datetime | None = None
    thoi_gian_xu_ly_giay: float
    thong_ke: ThongKeSuperstore
    thong_bao: str
