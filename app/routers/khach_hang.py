"""Router (lớp Controller) quản lý khách hàng."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin, yeu_cau_admin_hoac_staff
from app.models.tai_khoan import TaiKhoan
from app.schemas.khach_hang import (
    KhachHangCapNhat,
    KhachHangPhanHoi,
    KhachHangTaoMoi,
    XoaKhachHangPhanHoi,
)
from app.services.khach_hang import DichVuKhachHang

router = APIRouter(prefix="/api/customers", tags=["Quản lý Khách hàng (Customers)"])


@router.get(
    "",
    response_model=list[KhachHangPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Lấy danh sách / tìm kiếm khách hàng (Admin & Staff)",
)
def lay_danh_sach_khach_hang(
    tu_khoa: str | None = Query(
        default=None, description="Tìm theo mã, họ tên, SĐT, email hoặc địa chỉ"
    ),
    bo_qua: int = Query(default=0, ge=0, description="Số bản ghi bỏ qua"),
    gioi_han: int = Query(default=50, ge=1, le=100, description="Số bản ghi tối đa"),
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> list[KhachHangPhanHoi]:
    """Trả về danh sách khách hàng theo bộ lọc."""
    return DichVuKhachHang(db).lay_danh_sach(
        tu_khoa=tu_khoa,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_kh}",
    response_model=KhachHangPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết khách hàng (Admin & Staff)",
)
def xem_chi_tiet_khach_hang(
    ma_kh: str,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> KhachHangPhanHoi:
    """Tra cứu chi tiết một khách hàng theo mã."""
    return DichVuKhachHang(db).lay_theo_ma(ma_kh)


@router.post(
    "",
    response_model=KhachHangPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm mới khách hàng (Admin & Staff)",
)
def tao_khach_hang(
    du_lieu: KhachHangTaoMoi,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> KhachHangPhanHoi:
    """Tạo hồ sơ khách hàng mới."""
    return DichVuKhachHang(db).tao_moi(du_lieu)


@router.put(
    "/{ma_kh}",
    response_model=KhachHangPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật thông tin khách hàng (Admin & Staff)",
)
def cap_nhat_khach_hang(
    ma_kh: str,
    du_lieu: KhachHangCapNhat,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> KhachHangPhanHoi:
    """Cập nhật thông tin khách hàng theo mã."""
    return DichVuKhachHang(db).cap_nhat(ma_kh=ma_kh, du_lieu=du_lieu)


@router.delete(
    "/{ma_kh}",
    response_model=XoaKhachHangPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xóa khách hàng (Chỉ Admin)",
)
def xoa_khach_hang(
    ma_kh: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XoaKhachHangPhanHoi:
    """Xóa khách hàng khỏi hệ thống (chỉ Admin thực hiện, chặn nếu đã có đơn hàng)."""
    return DichVuKhachHang(db).xoa(ma_kh)