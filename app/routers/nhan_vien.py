"""Router (lớp Controller) quản lý nhân viên - chỉ dành cho Admin."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.nhan_vien import NhanVienCapNhat, NhanVienPhanHoi, NhanVienTaoMoi
from app.services.nhan_vien import DichVuNhanVien

router = APIRouter(prefix="/api/employees", tags=["Quản lý Nhân viên (Employees)"])


@router.get(
    "",
    response_model=list[NhanVienPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Lấy danh sách nhân viên (Chỉ Admin)",
)
def lay_danh_sach_nhan_vien(
    tu_khoa: str | None = Query(default=None, description="Tìm theo mã, họ tên, email hoặc SĐT"),
    dang_lam_viec: bool | None = Query(default=None, description="Lọc theo trạng thái làm việc"),
    bo_qua: int = Query(default=0, ge=0, description="Số bản ghi bỏ qua (phân trang)"),
    gioi_han: int = Query(default=50, ge=1, le=100, description="Số bản ghi tối đa trả về"),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[NhanVienPhanHoi]:
    """Trả về danh sách nhân viên theo bộ lọc."""
    return DichVuNhanVien(db).lay_danh_sach(
        tu_khoa=tu_khoa,
        dang_lam_viec=dang_lam_viec,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_nv}",
    response_model=NhanVienPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết nhân viên (Chỉ Admin)",
)
def xem_chi_tiet_nhan_vien(
    ma_nv: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhanVienPhanHoi:
    """Tra cứu chi tiết một nhân viên theo mã."""
    return DichVuNhanVien(db).lay_theo_ma(ma_nv)


@router.post(
    "",
    response_model=NhanVienPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm nhân viên mới (Chỉ Admin)",
)
def tao_nhan_vien(
    du_lieu: NhanVienTaoMoi,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhanVienPhanHoi:
    """Tạo hồ sơ nhân viên mới trong bảng nhan_vien."""
    return DichVuNhanVien(db).tao_moi(du_lieu)


@router.put(
    "/{ma_nv}",
    response_model=NhanVienPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật thông tin nhân viên (Chỉ Admin)",
)
def cap_nhat_nhan_vien(
    ma_nv: str,
    du_lieu: NhanVienCapNhat,
    tai_khoan_hien_tai: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhanVienPhanHoi:
    """Cập nhật thông tin hoặc trạng thái làm việc của nhân viên."""
    return DichVuNhanVien(db).cap_nhat(
        ma_nv=ma_nv,
        du_lieu=du_lieu,
        ma_nv_hien_tai=tai_khoan_hien_tai.ma_nv,
    )


@router.delete(
    "/{ma_nv}",
    response_model=NhanVienPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Cho nhân viên ngừng làm việc - xóa mềm (Chỉ Admin)",
)
def ngung_lam_viec_nhan_vien(
    ma_nv: str,
    tai_khoan_hien_tai: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhanVienPhanHoi:
    """Chuyển dang_lam_viec = False và khóa tài khoản liên kết (nếu có)."""
    return DichVuNhanVien(db).ngung_lam_viec(
        ma_nv=ma_nv,
        ma_nv_hien_tai=tai_khoan_hien_tai.ma_nv,
    )