"""Router (lớp Controller) quản trị tài khoản và phân quyền - chỉ dành cho Admin."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.auth import TaiKhoanPhanHoi
from app.schemas.tai_khoan import (
    CapNhatTrangThaiTaiKhoanYeuCau,
    CapNhatVaiTroYeuCau,
    DatLaiMatKhauYeuCau,
)
from app.services.tai_khoan import DichVuTaiKhoan

router = APIRouter(prefix="/api/accounts", tags=["Quản lý Tài khoản (Accounts)"])


@router.get(
    "",
    response_model=list[TaiKhoanPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Lấy danh sách tài khoản (Chỉ Admin)",
)
def lay_danh_sach_tai_khoan(
    vai_tro: Literal["ADMIN", "STAFF"] | None = Query(default=None, description="Lọc theo vai trò"),
    dang_hoat_dong: bool | None = Query(default=None, description="Lọc theo trạng thái hoạt động"),
    tu_khoa: str | None = Query(default=None, description="Tìm theo tên đăng nhập"),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=100),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[TaiKhoanPhanHoi]:
    """Liệt kê các tài khoản trong hệ thống (không bao giờ trả mật khẩu)."""
    return DichVuTaiKhoan(db).lay_danh_sach(
        vai_tro=vai_tro,
        dang_hoat_dong=dang_hoat_dong,
        tu_khoa=tu_khoa,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_tk}",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết tài khoản (Chỉ Admin)",
)
def xem_chi_tiet_tai_khoan(
    ma_tk: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TaiKhoanPhanHoi:
    """Tra cứu chi tiết một tài khoản theo ma_tk."""
    return DichVuTaiKhoan(db).lay_theo_ma(ma_tk)


@router.patch(
    "/{ma_tk}/role",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Thay đổi vai trò ADMIN/STAFF của tài khoản (Chỉ Admin)",
)
def cap_nhat_vai_tro_tai_khoan(
    ma_tk: str,
    du_lieu: CapNhatVaiTroYeuCau,
    tai_khoan_hien_tai: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TaiKhoanPhanHoi:
    """Cấp quyền ADMIN hoặc chuyển về STAFF cho một tài khoản."""
    return DichVuTaiKhoan(db).cap_nhat_vai_tro(
        ma_tk=ma_tk,
        vai_tro_moi=du_lieu.vai_tro,
        tai_khoan_hien_tai=tai_khoan_hien_tai,
    )


@router.patch(
    "/{ma_tk}/status",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Khóa hoặc mở khóa tài khoản (Chỉ Admin)",
)
def cap_nhat_trang_thai_tai_khoan(
    ma_tk: str,
    du_lieu: CapNhatTrangThaiTaiKhoanYeuCau,
    tai_khoan_hien_tai: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TaiKhoanPhanHoi:
    """Bật hoặc tắt trạng thái hoạt động của tài khoản."""
    return DichVuTaiKhoan(db).cap_nhat_trang_thai(
        ma_tk=ma_tk,
        dang_hoat_dong=du_lieu.dang_hoat_dong,
        tai_khoan_hien_tai=tai_khoan_hien_tai,
    )


@router.patch(
    "/{ma_tk}/reset-password",
    response_model=TaiKhoanPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Đặt lại mật khẩu cho tài khoản (Chỉ Admin)",
)
def dat_lai_mat_khau_tai_khoan(
    ma_tk: str,
    du_lieu: DatLaiMatKhauYeuCau,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TaiKhoanPhanHoi:
    """Đặt lại mật khẩu mới (được băm Argon2) cho một tài khoản bất kỳ."""
    return DichVuTaiKhoan(db).dat_lai_mat_khau(
        ma_tk=ma_tk,
        mat_khau_moi=du_lieu.mat_khau_moi,
    )