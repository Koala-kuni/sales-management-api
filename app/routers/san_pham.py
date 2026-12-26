"""Router (lớp Controller) quản lý sản phẩm và nhập kho."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin, yeu_cau_admin_hoac_staff
from app.models.tai_khoan import TaiKhoan
from app.schemas.san_pham import NhapKhoYeuCau, SanPhamCapNhat, SanPhamPhanHoi, SanPhamTaoMoi
from app.services.san_pham import DichVuSanPham

router = APIRouter(
    prefix="/api/products",
    tags=["Quản lý Sản phẩm (Products)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Không đủ quyền"},
    },
)
_KHONG_TIM_THAY = {404: {"description": "Không tìm thấy sản phẩm"}}
_LOI_LIEN_KET = {
    404: {"description": "Không tìm thấy loại sản phẩm hoặc nhà cung cấp"},
    409: {"description": "Trùng mã hoặc dữ liệu liên kết đã thay đổi"},
}


@router.get(
    "",
    response_model=list[SanPhamPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu sản phẩm (Admin & Staff)",
)
def lay_danh_sach_san_pham(
    tu_khoa: str | None = Query(default=None, max_length=255, description="Tìm theo mã hoặc tên"),
    ma_loai_sp: str | None = Query(default=None, min_length=1, max_length=20),
    dang_kinh_doanh: bool | None = Query(default=None),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=100),
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> list[SanPhamPhanHoi]:
    """Bỏ qua bộ lọc trạng thái để xem cả sản phẩm đã ngừng bán."""
    return DichVuSanPham(db).lay_danh_sach(
        tu_khoa=tu_khoa,
        ma_loai_sp=ma_loai_sp,
        dang_kinh_doanh=dang_kinh_doanh,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_sp}",
    response_model=SanPhamPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết sản phẩm (Admin & Staff)",
    responses=_KHONG_TIM_THAY,
)
def xem_chi_tiet_san_pham(
    ma_sp: str,
    _: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> SanPhamPhanHoi:
    """Xem giá bán, tồn kho và thông tin sản phẩm theo mã."""
    return DichVuSanPham(db).lay_theo_ma(ma_sp)


@router.post(
    "",
    response_model=SanPhamPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm sản phẩm (Admin)",
    responses=_LOI_LIEN_KET,
)
def tao_san_pham(
    du_lieu: SanPhamTaoMoi,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> SanPhamPhanHoi:
    """Giá bán là số nguyên VNĐ dương. Tồn ban đầu mặc định bằng 0 và được ghi vào nhật ký kho."""
    return DichVuSanPham(db, tai_khoan).tao_moi(du_lieu)


@router.put(
    "/{ma_sp}",
    response_model=SanPhamPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Sửa thông tin hoặc ngừng bán sản phẩm (Admin)",
    responses={
        404: {"description": "Không tìm thấy sản phẩm, loại hoặc nhà cung cấp"},
        409: {"description": "Dữ liệu liên kết đã thay đổi"},
    },
)
def cap_nhat_san_pham(
    ma_sp: str,
    du_lieu: SanPhamCapNhat,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> SanPhamPhanHoi:
    """Gửi dang_kinh_doanh bằng false để ngừng bán và giữ lịch sử giao dịch."""
    return DichVuSanPham(db).cap_nhat(ma_sp=ma_sp, du_lieu=du_lieu)


@router.post(
    "/{ma_sp}/restock",
    response_model=SanPhamPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Nhập thêm hàng (Admin)",
    responses=_KHONG_TIM_THAY | {409: {"description": "Tồn kho vượt giới hạn"}},
)
def nhap_kho(
    ma_sp: str,
    du_lieu: NhapKhoYeuCau,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> SanPhamPhanHoi:
    """Cộng số lượng nhập vào số tồn hiện tại, ghi nhật ký kho và trả lại sản phẩm."""
    return DichVuSanPham(db, tai_khoan).nhap_kho(ma_sp=ma_sp, du_lieu=du_lieu)
