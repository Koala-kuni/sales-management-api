"""Module quản lý kết nối PostgreSQL trên Neon và cấp phiên SQLAlchemy."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Lớp nền chung cho toàn bộ các lớp Model ORM."""

    pass


def get_db() -> Generator[Session, None, None]:
    """Cấp phiên làm việc SQLAlchemy cho từng yêu cầu API và tự đóng ở khối finally."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def khoi_tao_csdl() -> None:
    """Tạo các bảng trên PostgreSQL (Neon) nếu chưa tồn tại."""
    # Import package models để đăng ký tất cả lớp kế thừa Base vào metadata
    import app.models  # noqa: F401

    try:
        Base.metadata.create_all(bind=engine)
        print("Khởi tạo các bảng trên PostgreSQL (Neon) thành công!")
    except SQLAlchemyError as loi:
        print(f"Lỗi khi khởi tạo cơ sở dữ liệu: {loi}")
        raise


if __name__ == "__main__":
    khoi_tao_csdl()