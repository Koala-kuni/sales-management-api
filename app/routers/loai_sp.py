"""Router (lớp Controller) quản lý loại sản phẩm."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin, yeu_cau_admin_hoac_staff
from app.models.tai_khoan import TaiKhoan
from app.schemas.loai_sp import (
    LoaiSPCapNhat,
    LoaiSPPhanHoi,
    LoaiSPTaoMoi,
    XoaLoaiSPPhanHoi,
)
from app.services.loai_sp import DichVuLoaiSP

router = APIRouter(
    prefix="/api/categories",
    tags=["Quản lý Loại sản phẩm (Categories)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Không đủ quyền"},
    },
)
_KHONG_TIM_THAY = {404: {"description": "Không tìm thấy loại sản phẩm"}}
_TRUNG = {409: {"description": "Trùng mã hoặc tên loại"}}


@router.get(
    "",
    response_model=list[LoaiSPPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu loại sản phẩm (Admin & Staff)",
)
def lay_danh_sach_loai_sp(
    tu_khoa: str | None = Query(
        default=None, max_length=255, description="Tìm theo mã, tên loại hoặc mô tả"
    ),
    bo_qua: int = Query(default=0, ge=0, description="Số bản ghi bỏ qua"),
    gioi_han: int = Query(default=50, ge=1, le=100, description="Số bản ghi tối đa"),
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> list[LoaiSPPhanHoi]:
    """Trả về danh sách loại sản phẩm theo bộ lọc."""
    return DichVuLoaiSP(db).lay_danh_sach(
        tu_khoa=tu_khoa,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_loai_sp}",
    response_model=LoaiSPPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem loại sản phẩm (Admin & Staff)",
    responses=_KHONG_TIM_THAY,
)
def xem_loai_sp(
    ma_loai_sp: str,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> LoaiSPPhanHoi:
    """Tra cứu chi tiết loại sản phẩm theo mã."""
    return DichVuLoaiSP(db).lay_theo_ma(ma=ma_loai_sp)


@router.post(
    "",
    response_model=LoaiSPPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm loại sản phẩm (Admin)",
    responses=_TRUNG,
)
def tao_loai_sp(
    du_lieu: LoaiSPTaoMoi,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LoaiSPPhanHoi:
    """Tạo mới loại sản phẩm."""
    return DichVuLoaiSP(db).tao_moi(du_lieu=du_lieu)


@router.put(
    "/{ma_loai_sp}",
    response_model=LoaiSPPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật loại sản phẩm (Admin)",
    responses=_KHONG_TIM_THAY | _TRUNG,
)
def cap_nhat_loai_sp(
    ma_loai_sp: str,
    du_lieu: LoaiSPCapNhat,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LoaiSPPhanHoi:
    """Chỉ gửi các trường muốn thay đổi. Mã định danh được giữ nguyên."""
    return DichVuLoaiSP(db).cap_nhat(ma=ma_loai_sp, du_lieu=du_lieu)


@router.delete(
    "/{ma_loai_sp}",
    response_model=XoaLoaiSPPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xóa loại sản phẩm chưa sử dụng (Admin)",
    responses=_KHONG_TIM_THAY | {409: {"description": "Đã có sản phẩm liên kết"}},
)
def xoa_loai_sp(
    ma_loai_sp: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XoaLoaiSPPhanHoi:
    """Chỉ xóa loại sản phẩm khi chưa có sản phẩm liên kết."""
    return DichVuLoaiSP(db).xoa(ma=ma_loai_sp)
