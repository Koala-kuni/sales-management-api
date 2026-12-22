"""Router (lớp Controller) khai báo các API xác thực tài khoản."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import lay_tai_khoan_hien_tai, yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.auth import (
    DangKyTaiKhoanYeuCau,
    DangNhapPhanHoi,
    DangNhapYeuCau,
    TaiKhoanPhanHoi,
)
from app.services.auth import DichVuXacThuc

router = APIRouter(prefix="/api/auth", tags=["Xác thực (Auth)"])


@router.post(
    "/register",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản nhân viên (Chỉ Admin)",
)
def dang_ky_tai_khoan(
    du_lieu: DangKyTaiKhoanYeuCau,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TaiKhoanPhanHoi:
    """Admin tạo tài khoản mới gắn với một nhân viên đã có trong bảng nhan_vien."""
    dich_vu = DichVuXacThuc(db)
    return dich_vu.dang_ky_tai_khoan(du_lieu)


@router.post(
    "/login",
    response_model=DangNhapPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Đăng nhập lấy JWT Access Token",
)
def dang_nhap(
    du_lieu: DangNhapYeuCau,
    db: Session = Depends(get_db),
) -> DangNhapPhanHoi:
    """Kiểm tra tên đăng nhập, mật khẩu và trả về JWT token có thời hạn."""
    dich_vu = DichVuXacThuc(db)
    return dich_vu.dang_nhap(du_lieu)


@router.get(
    "/me",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem thông tin tài khoản hiện đang đăng nhập",
)
def xem_tai_khoan_hien_tai(
    tai_khoan_hien_tai: TaiKhoan = Depends(lay_tai_khoan_hien_tai),
) -> TaiKhoanPhanHoi:
    """Trả về thông tin tài khoản và nhân viên tương ứng với JWT token đang gửi."""
    return DichVuXacThuc.chuyen_doi_phan_hoi(tai_khoan_hien_tai)