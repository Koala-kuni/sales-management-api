"""Model ánh xạ bảng khach_hang trên PostgreSQL."""

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class KhachHang(Base):
    """Lớp thực thể biểu diễn khách hàng mua hàng."""

    __tablename__ = "khach_hang"

    ma_kh: Mapped[str] = mapped_column(String(20), primary_key=True)
    ho_ten: Mapped[str] = mapped_column(String(100), nullable=False)
    # Trong PostgreSQL, cột UNIQUE vẫn cho phép nhiều giá trị NULL
    # -> Khớp yêu cầu: chỉ kiểm tra trùng SĐT khi có nhập
    sdt: Mapped[str | None] = mapped_column(String(15), unique=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dia_chi: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ngay_tao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    def __str__(self) -> str:
        """Ghi đè phương thức chuỗi hóa đối tượng khách hàng."""
        return f"KhachHang(ma_kh='{self.ma_kh}', ho_ten='{self.ho_ten}', sdt='{self.sdt}')"