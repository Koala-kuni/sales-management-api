"""Lớp dịch vụ trừu tượng cơ sở (áp dụng ABC và @abstractmethod theo Bài 8 OOP)."""

from abc import ABC, abstractmethod
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


class DichVuCoSo(ABC):
    """Lớp trừu tượng định nghĩa khung xử lý dữ liệu và quản lý giao dịch CSDL."""

    def __init__(self, db: Session) -> None:
        self._db: Session = db

    def _luu_thay_doi(self, doi_tuong: Any = None) -> None:
        """Thực hiện commit giao dịch, tự động rollback nếu phát sinh lỗi SQLAlchemy."""
        try:
            self._db.commit()
            if doi_tuong is not None:
                self._db.refresh(doi_tuong)
        except SQLAlchemyError as loi:
            self._db.rollback()
            raise loi

    @abstractmethod
    def lay_danh_sach(self, *args: Any, **kwargs: Any) -> list[Any]:
        """Truy vấn danh sách bản ghi có hỗ trợ lọc/tìm kiếm."""

    @abstractmethod
    def lay_theo_ma(self, ma: str) -> Any:
        """Truy vấn chi tiết một bản ghi theo khóa chính."""