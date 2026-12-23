"""Model ánh xạ bảng don_hang trên PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.ctdh import ChiTietDonHang
    from app.models.khach_hang import KhachHang
    from app.models.nhan_vien import NhanVien


class DonHang(Base):
    """Lớp thực thể biểu diễn đơn hàng của nhân viên bán hàng."""

    __tablename__ = "don_hang"
    __table_args__ = (
        CheckConstraint("ma_dh ~ '[^[:space:]]'", name="chk_don_hang_ma"),
        CheckConstraint("thanh_tien >= 0", name="chk_don_hang_thanh_tien"),
        CheckConstraint(
            "trang_thai IN ('COMPLETED', 'CANCELLED')", name="chk_don_hang_trang_thai"
        ),
        CheckConstraint(
            "(trang_thai = 'COMPLETED' AND ngay_huy IS NULL) OR "
            "(trang_thai = 'CANCELLED' AND ngay_huy IS NOT NULL AND ngay_huy >= ngay_dh)",
            name="chk_don_hang_ngay_huy",
        ),
    )

    ma_dh: Mapped[str] = mapped_column(String(20), primary_key=True)
    ngay_dh: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    thanh_tien: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    # Khách mua lẻ có thể không cung cấp thông tin.
    ma_kh: Mapped[str | None] = mapped_column(
        String(20), ForeignKey("khach_hang.ma_kh", ondelete="RESTRICT"), nullable=True
    )
    ma_nv: Mapped[str] = mapped_column(
        String(20), ForeignKey("nhan_vien.ma_nv", ondelete="RESTRICT"), nullable=False
    )
    trang_thai: Mapped[str] = mapped_column(
        String(20), nullable=False, default="COMPLETED", server_default="COMPLETED"
    )
    ngay_huy: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    nhan_vien: Mapped[NhanVien] = relationship()
    khach_hang: Mapped[KhachHang | None] = relationship()
    chi_tiet: Mapped[list[ChiTietDonHang]] = relationship(
        back_populates="don_hang", passive_deletes="all"
    )

    def __str__(self) -> str:
        return f"DonHang(ma_dh='{self.ma_dh}', trang_thai='{self.trang_thai}')"
