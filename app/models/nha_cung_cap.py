"""Model ánh xạ bảng nha_cung_cap trên PostgreSQL."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.san_pham import SanPham


class NhaCungCap(Base):
    """Lớp thực thể biểu diễn nhà cung cấp hàng hóa."""

    __tablename__ = "nha_cung_cap"
    __table_args__ = (
        CheckConstraint("ma_ncc ~ '[^[:space:]]'", name="chk_nha_cung_cap_ma"),
        CheckConstraint("ten_ncc ~ '[^[:space:]]'", name="chk_nha_cung_cap_ten"),
    )

    ma_ncc: Mapped[str] = mapped_column(String(20), primary_key=True)
    ten_ncc: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sdt: Mapped[str | None] = mapped_column(String(15), unique=True, nullable=True)
    dia_chi: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dang_hop_tac: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    danh_sach_san_pham: Mapped[list[SanPham]] = relationship(
        back_populates="nha_cung_cap", passive_deletes="all"
    )

    def __str__(self) -> str:
        return f"NhaCungCap(ma_ncc='{self.ma_ncc}', ten_ncc='{self.ten_ncc}')"
