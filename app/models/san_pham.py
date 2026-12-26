"""Model ánh xạ bảng san_pham trên PostgreSQL."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.ctdh import ChiTietDonHang
    from app.models.lich_su_kho import LichSuKho
    from app.models.loai_sp import LoaiSP
    from app.models.nha_cung_cap import NhaCungCap


class SanPham(Base):
    """Lớp thực thể biểu diễn sản phẩm, giá bán hiện tại và tồn kho."""

    __tablename__ = "san_pham"
    __table_args__ = (
        CheckConstraint("ma_sp ~ '[^[:space:]]'", name="chk_san_pham_ma"),
        CheckConstraint("ten_sp ~ '[^[:space:]]'", name="chk_san_pham_ten"),
        CheckConstraint("don_gia > 0", name="chk_san_pham_don_gia"),
        CheckConstraint("ton_kho >= 0", name="chk_san_pham_ton_kho"),
    )

    ma_sp: Mapped[str] = mapped_column(String(20), primary_key=True)
    ten_sp: Mapped[str] = mapped_column(String(255), nullable=False)
    ma_loai_sp: Mapped[str] = mapped_column(
        String(20), ForeignKey("loai_sp.ma_loai_sp", ondelete="RESTRICT"), nullable=False
    )
    ma_ncc: Mapped[str] = mapped_column(
        String(20), ForeignKey("nha_cung_cap.ma_ncc", ondelete="RESTRICT"), nullable=False
    )
    don_gia: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    ton_kho: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    dang_kinh_doanh: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    loai_sp: Mapped[LoaiSP] = relationship(back_populates="danh_sach_san_pham")
    nha_cung_cap: Mapped[NhaCungCap] = relationship(back_populates="danh_sach_san_pham")
    chi_tiet_don_hang: Mapped[list[ChiTietDonHang]] = relationship(
        back_populates="san_pham", passive_deletes="all"
    )
    lich_su_kho: Mapped[list[LichSuKho]] = relationship(
        back_populates="san_pham", passive_deletes="all"
    )

    def __str__(self) -> str:
        return f"SanPham(ma_sp='{self.ma_sp}', ten_sp='{self.ten_sp}', ton_kho={self.ton_kho})"
