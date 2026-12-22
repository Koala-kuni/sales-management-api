"""Router (lớp Controller) quản lý nhà cung cấp."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin, yeu_cau_admin_hoac_staff
from app.models.tai_khoan import TaiKhoan
from app.schemas.nha_cung_cap import (
    NhaCungCapCapNhat,
    NhaCungCapPhanHoi,
    NhaCungCapTaoMoi,
    XoaNhaCungCapPhanHoi,
)
from app.services.nha_cung_cap import DichVuNhaCungCap

router = APIRouter(
    prefix="/api/suppliers",
    tags=["Quản lý Nhà cung cấp (Suppliers)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Không đủ quyền"},
    },
)
_KHONG_TIM_THAY = {404: {"description": "Không tìm thấy nhà cung cấp"}}
_TRUNG = {409: {"description": "Trùng mã hoặc số điện thoại"}}


@router.get(
    "",
    response_model=list[NhaCungCapPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu nhà cung cấp (Admin & Staff)",
)
def lay_danh_sach_nha_cung_cap(
    tu_khoa: str | None = Query(
        default=None, max_length=255, description="Tìm theo mã, tên, SĐT, email hoặc địa chỉ"
    ),
    bo_qua: int = Query(default=0, ge=0, description="Số bản ghi bỏ qua"),
    gioi_han: int = Query(default=50, ge=1, le=100, description="Số bản ghi tối đa"),
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> list[NhaCungCapPhanHoi]:
    """Trả về danh sách nhà cung cấp theo bộ lọc."""
    return DichVuNhaCungCap(db).lay_danh_sach(
        tu_khoa=tu_khoa,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_ncc}",
    response_model=NhaCungCapPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem nhà cung cấp (Admin & Staff)",
    responses=_KHONG_TIM_THAY,
)
def xem_nha_cung_cap(
    ma_ncc: str,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> NhaCungCapPhanHoi:
    """Tra cứu chi tiết nhà cung cấp theo mã."""
    return DichVuNhaCungCap(db).lay_theo_ma(ma=ma_ncc)


@router.post(
    "",
    response_model=NhaCungCapPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm nhà cung cấp (Admin)",
    responses=_TRUNG,
)
def tao_nha_cung_cap(
    du_lieu: NhaCungCapTaoMoi,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhaCungCapPhanHoi:
    """Tạo mới nhà cung cấp."""
    return DichVuNhaCungCap(db).tao_moi(du_lieu=du_lieu)


@router.put(
    "/{ma_ncc}",
    response_model=NhaCungCapPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật nhà cung cấp (Admin)",
    responses=_KHONG_TIM_THAY | _TRUNG,
)
def cap_nhat_nha_cung_cap(
    ma_ncc: str,
    du_lieu: NhaCungCapCapNhat,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> NhaCungCapPhanHoi:
    """Chỉ gửi các trường muốn thay đổi. Mã định danh được giữ nguyên."""
    return DichVuNhaCungCap(db).cap_nhat(ma=ma_ncc, du_lieu=du_lieu)


@router.delete(
    "/{ma_ncc}",
    response_model=XoaNhaCungCapPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xóa nhà cung cấp chưa sử dụng (Admin)",
    responses=_KHONG_TIM_THAY | {409: {"description": "Đã có sản phẩm liên kết"}},
)
def xoa_nha_cung_cap(
    ma_ncc: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XoaNhaCungCapPhanHoi:
    """Chỉ xóa nhà cung cấp khi chưa có sản phẩm liên kết."""
    return DichVuNhaCungCap(db).xoa(ma=ma_ncc)
