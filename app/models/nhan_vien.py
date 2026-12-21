"""Model ánh xạ bảng nhan_vien trên PostgreSQL."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.tai_khoan import TaiKhoan


class NhanVien(Base):
    """Lớp thực thể biểu diễn nhân viên trong hệ thống."""

    __tablename__ = "nhan_vien"
    __table_args__ = (
        CheckConstraint("luong_cb >= 0", name="chk_nhan_vien_luong_cb"),
    )

    ma_nv: Mapped[str] = mapped_column(String(20), primary_key=True)
    ho_ten: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    sdt: Mapped[str | None] = mapped_column(String(15), unique=True, nullable=True)
    chuc_vu: Mapped[str] = mapped_column(
        String(50), nullable=False, default="Nhân viên bán hàng"
    )
    luong_cb: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    dang_lam_viec: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Quan hệ 1-1: Một nhân viên gắn với tối đa một tài khoản đăng nhập
    tai_khoan: Mapped[TaiKhoan | None] = relationship(
        back_populates="nhan_vien",
        uselist=False,
    )

    def is_dang_lam_viec(self) -> bool:
        """Kiểm tra nhân viên hiện còn đang làm việc hay không."""
        return bool(self.dang_lam_viec)

    def __str__(self) -> str:
        """Ghi đè phương thức chuỗi hóa đối tượng nhân viên."""
        return f"NhanVien(ma_nv='{self.ma_nv}', ho_ten='{self.ho_ten}', chuc_vu='{self.chuc_vu}')"