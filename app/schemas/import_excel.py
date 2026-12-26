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
