"""Model ánh xạ bảng loai_sp trên PostgreSQL."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.san_pham import SanPham


class LoaiSP(Base):
    """Lớp thực thể biểu diễn loại sản phẩm."""

    __tablename__ = "loai_sp"

    ma_loai_sp: Mapped[str] = mapped_column(String(20), primary_key=True)
    ten_loai_sp: Mapped[str] = mapped_column(String(100), nullable=False)
    mo_ta: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        CheckConstraint("ma_loai_sp ~ '[^[:space:]]'", name="chk_loai_sp_ma"),
        CheckConstraint("ten_loai_sp ~ '[^[:space:]]'", name="chk_loai_sp_ten"),
        # So sánh tên sau khi gộp khoảng trắng và chuyển về chữ thường.
        Index(
            "uq_loai_sp_ten_chuan_hoa",
            func.lower(func.trim(func.regexp_replace(ten_loai_sp, "[[:space:]]+", " ", "g"))),
            unique=True,
        ),
    )

    danh_sach_san_pham: Mapped[list[SanPham]] = relationship(
        back_populates="loai_sp", passive_deletes="all"
    )

    def __str__(self) -> str:
        return f"LoaiSP(ma_loai_sp='{self.ma_loai_sp}', ten_loai_sp='{self.ten_loai_sp}')"
