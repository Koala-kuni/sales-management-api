"""Dependency dùng chung để xác thực JWT và kiểm tra phân quyền RBAC."""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import KhongCoQuyenTruyCap, LoiXacThuc
from app.core.security import giai_ma_access_token
from app.database import get_db
from app.models.tai_khoan import TaiKhoan

# Đọc header "Authorization: Bearer <token>" từ Postman hoặc Swagger UI
_bao_mat_bearer = HTTPBearer(auto_error=False)


def lay_tai_khoan_hien_tai(
    thong_tin_xac_thuc: HTTPAuthorizationCredentials | None = Depends(_bao_mat_bearer),
    db: Session = Depends(get_db),
) -> TaiKhoan:
    """Giải mã JWT, truy vấn tài khoản trên Neon và kiểm tra trạng thái hoạt động."""
    if thong_tin_xac_thuc is None or not thong_tin_xac_thuc.credentials:
        raise LoiXacThuc("Thiếu token xác thực (Authorization: Bearer <token>).")

    payload = giai_ma_access_token(thong_tin_xac_thuc.credentials)
    ma_tk = payload.get("sub")
    if not ma_tk:
        raise LoiXacThuc("Token không chứa định danh tài khoản hợp lệ.")

    cau_lenh = (
        select(TaiKhoan)
        .options(joinedload(TaiKhoan.nhan_vien))
        .where(TaiKhoan.ma_tk == ma_tk)
    )
    tai_khoan = db.execute(cau_lenh).scalar_one_or_none()

    if tai_khoan is None:
        raise LoiXacThuc("Tài khoản không tồn tại trong hệ thống.")
    if not tai_khoan.is_hoat_dong():
        raise LoiXacThuc("Tài khoản hiện đang bị khóa, không thể truy cập.")
    if tai_khoan.nhan_vien is None or not tai_khoan.nhan_vien.is_dang_lam_viec():
        raise LoiXacThuc("Nhân viên gắn với tài khoản này đã ngừng làm việc.")

    return tai_khoan


def yeu_cau_vai_tro(*vai_tro_cho_phep: str) -> Callable[[TaiKhoan], TaiKhoan]:
    """Hàm tạo dependency kiểm tra quyền (áp dụng *args và hàm lồng nhau ở Bài 5)."""

    def kiem_tra_quyen(
        tai_khoan_hien_tai: TaiKhoan = Depends(lay_tai_khoan_hien_tai),
    ) -> TaiKhoan:
        if tai_khoan_hien_tai.vai_tro not in vai_tro_cho_phep:
            ds_quyen = ", ".join(vai_tro_cho_phep)
            raise KhongCoQuyenTruyCap(
                f"Chức năng này chỉ dành cho vai trò: {ds_quyen}."
            )
        return tai_khoan_hien_tai

    return kiem_tra_quyen


# Các dependency dựng sẵn để TV1 và TV2 tái sử dụng nhanh (nguyên tắc DRY)
yeu_cau_admin = yeu_cau_vai_tro("ADMIN")
yeu_cau_admin_hoac_staff = yeu_cau_vai_tro("ADMIN", "STAFF")