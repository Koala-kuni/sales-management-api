"""Model ánh xạ bảng lich_su_kho lưu nhật ký biến động tồn kho (thẻ kho)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.don_hang import DonHang
    from app.models.lo_import import LoImport
    from app.models.nhan_vien import NhanVien
    from app.models.san_pham import SanPham


class LoaiGiaoDichKho(str, Enum):
    """Phân loại mọi nghiệp vụ làm phát sinh hoặc thay đổi số dư tồn kho."""

    TON_DAU = "TON_DAU"
    NHAP_THU_CONG = "NHAP_THU_CONG"
    NHAP_EXCEL = "NHAP_EXCEL"
    BAN_HANG = "BAN_HANG"
    HOAN_HUY_DON = "HOAN_HUY_DON"
    DIEU_CHINH = "DIEU_CHINH"


class NguonTonDau(str, Enum):
    """Phân loại nguồn gốc bản ghi TON_DAU để báo cáo kho xử lý chính xác sản phẩm mới vs có sẵn."""

    HE_THONG = "HE_THONG"
    TAO_MOI_SP = "TAO_MOI_SP"
    TU_DONG = "TU_DONG"


# BigInteger trên PostgreSQL (BIGSERIAL), tự chuyển sang INTEGER trên SQLite để autoincrement hoạt động.
KhoaChinhTuTang = BigInteger().with_variant(Integer, "sqlite")


class LichSuKho(Base):
    """Lớp thực thể lưu bất biến (append-only) từng biến động tồn kho của sản phẩm."""

    __tablename__ = "lich_su_kho"
    __table_args__ = (
        CheckConstraint(
            "loai_giao_dich IN ("
            "'TON_DAU', 'NHAP_THU_CONG', 'NHAP_EXCEL', "
            "'BAN_HANG', 'HOAN_HUY_DON', 'DIEU_CHINH'"
            ")",
            name="chk_lich_su_kho_loai",
        ),
        CheckConstraint("ton_truoc >= 0", name="chk_lich_su_kho_ton_truoc"),
        CheckConstraint("ton_sau >= 0", name="chk_lich_su_kho_ton_sau"),
        CheckConstraint(
            "ton_sau = ton_truoc + so_luong_thay_doi",
            name="chk_lich_su_kho_can_doi",
        ),
        CheckConstraint(
            "(loai_giao_dich = 'TON_DAU' AND so_luong_thay_doi >= 0) OR "
            "(loai_giao_dich IN ('NHAP_THU_CONG', 'NHAP_EXCEL', 'HOAN_HUY_DON') AND so_luong_thay_doi > 0) OR "
            "(loai_giao_dich = 'BAN_HANG' AND so_luong_thay_doi < 0) OR "
            "(loai_giao_dich = 'DIEU_CHINH' AND so_luong_thay_doi <> 0)",
            name="chk_lich_su_kho_dau_so_luong",
        ),
        CheckConstraint(
            "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')",
            name="chk_lich_su_kho_nguon_ton_dau",
        ),
        # Ngăn hoàn kho hai lần cho cùng một đơn hàng và sản phẩm ở tầng CSDL.
        Index(
            "uq_lich_su_kho_hoan_huy_don_sp",
            "ma_dh",
            "ma_sp",
            unique=True,
            postgresql_where=text("loai_giao_dich = 'HOAN_HUY_DON' AND ma_dh IS NOT NULL"),
            sqlite_where=text("loai_giao_dich = 'HOAN_HUY_DON' AND ma_dh IS NOT NULL"),
        ),
        # Ngăn ghi trùng tồn đầu hai lần cho cùng một sản phẩm ở tầng CSDL.
        Index(
            "uq_lich_su_kho_ton_dau_sp",
            "ma_sp",
            unique=True,
            postgresql_where=text("loai_giao_dich = 'TON_DAU'"),
            sqlite_where=text("loai_giao_dich = 'TON_DAU'"),
        ),
        Index("ix_lich_su_kho_ma_sp_thoi_gian", "ma_sp", "thoi_gian", "ma_lich_su"),
    )

    ma_lich_su: Mapped[int] = mapped_column(
        KhoaChinhTuTang, primary_key=True, autoincrement=True
    )
    ma_sp: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("san_pham.ma_sp", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    thoi_gian: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        index=True,
    )
    # Cho phép NULL khi hệ thống tự động khởi tạo tồn đầu (ví dụ dữ liệu Superstore).
    ma_nv: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("nhan_vien.ma_nv", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    loai_giao_dich: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    # Phân biệt tồn đầu khởi tạo hệ thống (HE_THONG), tạo SP mới (TAO_MOI_SP), hay tự động (TU_DONG)
    nguon_ton_dau: Mapped[str | None] = mapped_column(String(20), nullable=True)
    so_luong_thay_doi: Mapped[int] = mapped_column(Integer, nullable=False)
    ton_truoc: Mapped[int] = mapped_column(Integer, nullable=False)
    ton_sau: Mapped[int] = mapped_column(Integer, nullable=False)
    ma_dh: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("don_hang.ma_dh", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    ma_lo: Mapped[str | None] = mapped_column(
        String(40),
        ForeignKey("lo_import.ma_lo", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    ghi_chu: Mapped[str | None] = mapped_column(String(255), nullable=True)

    san_pham: Mapped[SanPham] = relationship(back_populates="lich_su_kho")
    nhan_vien: Mapped[NhanVien | None] = relationship()
    don_hang: Mapped[DonHang | None] = relationship()
    lo_import: Mapped[LoImport | None] = relationship(back_populates="cac_giao_dich_kho")

    def __str__(self) -> str:
        return (
            f"LichSuKho(ma_lich_su={self.ma_lich_su}, ma_sp='{self.ma_sp}', "
            f"loai='{self.loai_giao_dich}', thay_doi={self.so_luong_thay_doi:+d}, "
            f"ton_sau={self.ton_sau})"
        )
