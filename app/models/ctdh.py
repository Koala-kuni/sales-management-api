"""Model ánh xạ bảng ctdh trên PostgreSQL."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.don_hang import DonHang
    from app.models.san_pham import SanPham


class ChiTietDonHang(Base):
    """Mỗi cặp đơn hàng và sản phẩm chỉ có một dòng chi tiết."""

    __tablename__ = "ctdh"
    __table_args__ = (
        CheckConstraint("so_luong > 0", name="chk_ctdh_so_luong"),
        CheckConstraint("don_gia > 0", name="chk_ctdh_don_gia"),
    )

    ma_dh: Mapped[str] = mapped_column(
        String(20), ForeignKey("don_hang.ma_dh", ondelete="RESTRICT"), primary_key=True
    )
    ma_sp: Mapped[str] = mapped_column(
        String(20), ForeignKey("san_pham.ma_sp", ondelete="RESTRICT"), primary_key=True
    )
    so_luong: Mapped[int] = mapped_column(Integer, nullable=False)
    # Lưu giá lúc bán để thay đổi giá sản phẩm không làm sai lịch sử.
    don_gia: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    don_hang: Mapped[DonHang] = relationship(back_populates="chi_tiet")
    san_pham: Mapped[SanPham] = relationship(back_populates="chi_tiet_don_hang")

    def __str__(self) -> str:
        return f"ChiTietDonHang(ma_dh='{self.ma_dh}', ma_sp='{self.ma_sp}', so_luong={self.so_luong})"
