"""Model ánh xạ bảng lo_import lưu trạng thái và nội dung các lô nhập từ Excel."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.lich_su_kho import LichSuKho
    from app.models.nhan_vien import NhanVien


class LoaiImportExcel(str, Enum):
    """Ba loại mẫu nhập dữ liệu Excel tách biệt nghiệp vụ."""

    TAO_SAN_PHAM = "TAO_SAN_PHAM"
    NHAP_THEM_HANG = "NHAP_THEM_HANG"
    SUPERSTORE = "SUPERSTORE"


class TrangThaiLoImport(str, Enum):
    """Vòng đời xử lý của một lô nhập Excel."""

    PREVIEW = "PREVIEW"
    CONFIRMED = "CONFIRMED"
    INVALID = "INVALID"


class LoImport(Base):
    """Lớp thực thể biểu diễn một lô nhập dữ liệu từ file Excel."""

    __tablename__ = "lo_import"
    __table_args__ = (
        CheckConstraint("length(trim(ma_lo)) > 0", name="chk_lo_import_ma_lo"),
        CheckConstraint(
            "loai_import IN ('TAO_SAN_PHAM', 'NHAP_THEM_HANG', 'SUPERSTORE')",
            name="chk_lo_import_loai",
        ),
        CheckConstraint(
            "trang_thai IN ('PREVIEW', 'CONFIRMED', 'INVALID')",
            name="chk_lo_import_trang_thai",
        ),
        CheckConstraint("tong_so_dong >= 0", name="chk_lo_import_tong_so_dong"),
        CheckConstraint("so_dong_hop_le >= 0", name="chk_lo_import_so_dong_hop_le"),
        CheckConstraint("so_dong_loi >= 0", name="chk_lo_import_so_dong_loi"),
    )

    ma_lo: Mapped[str] = mapped_column(String(40), primary_key=True)
    loai_import: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    ten_file: Mapped[str] = mapped_column(String(255), nullable=False)
    ma_bam_file: Mapped[str] = mapped_column(String(64), nullable=False)
    # Mã UUID riêng cho từng phiên preview (nullable để tương thích dữ liệu cũ trước migration)
    ma_phien_preview: Mapped[str | None] = mapped_column(String(36), nullable=True)
    trang_thai: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TrangThaiLoImport.PREVIEW.value, index=True
    )
    ma_nv: Mapped[str] = mapped_column(
        String(20), ForeignKey("nhan_vien.ma_nv", ondelete="RESTRICT"), nullable=False
    )
    ngay_tao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    ngay_xac_nhan: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    tong_so_dong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    so_dong_hop_le: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    so_dong_loi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Lưu chuỗi JSON để tương thích cả PostgreSQL lẫn SQLite trong kiểm thử
    du_lieu_xem_truoc_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    danh_sach_loi_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ket_qua_thuc_thi_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    nhan_vien: Mapped[NhanVien] = relationship()
    cac_giao_dich_kho: Mapped[list[LichSuKho]] = relationship(
        back_populates="lo_import", passive_deletes="all"
    )

    def __str__(self) -> str:
        return (
            f"LoImport(ma_lo='{self.ma_lo}', loai_import='{self.loai_import}', "
            f"trang_thai='{self.trang_thai}')"
        )
