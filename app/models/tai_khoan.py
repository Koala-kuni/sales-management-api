"""Model ánh xạ bảng tai_khoan phục vụ xác thực JWT và phân quyền RBAC."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.nhan_vien import NhanVien


class TaiKhoan(Base):
    """Lớp thực thể biểu diễn tài khoản đăng nhập của nhân viên."""

    __tablename__ = "tai_khoan"
    __table_args__ = (
        CheckConstraint("vai_tro IN ('ADMIN', 'STAFF')", name="chk_tai_khoan_vai_tro"),
    )

    ma_tk: Mapped[str] = mapped_column(String(20), primary_key=True)
    ten_dang_nhap: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    mat_khau_bam: Mapped[str] = mapped_column(String(255), nullable=False)
    vai_tro: Mapped[str] = mapped_column(String(20), nullable=False, default="STAFF")
    dang_hoat_dong: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ma_nv: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("nhan_vien.ma_nv", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    ngay_tao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Quan hệ 1-1 ngược về bảng nhan_vien
    nhan_vien: Mapped[NhanVien] = relationship(back_populates="tai_khoan")

    def is_admin(self) -> bool:
        """Kiểm tra tài khoản có thuộc vai trò quản trị viên (ADMIN) hay không."""
        return self.vai_tro == "ADMIN"

    def is_hoat_dong(self) -> bool:
        """Kiểm tra tài khoản có đang được phép đăng nhập hay không."""
        return bool(self.dang_hoat_dong)

    def __str__(self) -> str:
        """Ghi đè chuỗi hiển thị, tuyệt đối không xuất mat_khau_bam."""
        return (
            f"TaiKhoan(ma_tk='{self.ma_tk}', ten_dang_nhap='{self.ten_dang_nhap}', "
            f"vai_tro='{self.vai_tro}', ma_nv='{self.ma_nv}')"
        )