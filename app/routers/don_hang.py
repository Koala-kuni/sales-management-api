"""Router (lớp Controller) quản lý đơn hàng."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin, yeu_cau_admin_hoac_staff
from app.models.tai_khoan import TaiKhoan
from app.schemas.don_hang import DonHangPhanHoi, DonHangTaoMoi, DonHangTomTat
from app.services.don_hang import DichVuDonHang

router = APIRouter(
    prefix="/api/orders",
    tags=["Quản lý Đơn hàng (Orders)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Không đủ quyền"},
    },
)


@router.post(
    "",
    response_model=DonHangPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Lập đơn bán hàng (Admin & Staff)",
    responses={
        404: {"description": "Không tìm thấy khách hàng hoặc sản phẩm"},
        409: {"description": "Trùng mã, thiếu hàng, ngừng bán hoặc tổng tiền quá lớn"},
    },
)
def tao_don_hang(
    du_lieu: DonHangTaoMoi,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> DonHangPhanHoi:
    """Lấy nhân viên từ tài khoản, lấy giá từ CSDL và gộp các dòng trùng mã."""
    return DichVuDonHang(db, tai_khoan).tao_moi(du_lieu)


@router.get(
    "",
    response_model=list[DonHangTomTat],
    status_code=status.HTTP_200_OK,
    summary="Xem danh sách đơn hàng (Admin & Staff)",
)
def lay_danh_sach_don_hang(
    bo_qua: int = Query(default=0, ge=0, description="Số đơn bỏ qua"),
    gioi_han: int = Query(default=50, ge=1, le=100, description="Số đơn tối đa"),
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> list[DonHangTomTat]:
    """Admin xem tất cả đơn, Staff chỉ xem đơn do chính mình lập."""
    return DichVuDonHang(db, tai_khoan).lay_danh_sach(
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_dh}",
    response_model=DonHangPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết đơn hàng (Admin & Staff)",
    responses={404: {"description": "Không tìm thấy đơn trong phạm vi được xem"}},
)
def xem_chi_tiet_don_hang(
    ma_dh: str,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin_hoac_staff),
    db: Session = Depends(get_db),
) -> DonHangPhanHoi:
    """Staff chỉ xem được chi tiết đơn của mình, kể cả đơn đã hủy."""
    return DichVuDonHang(db, tai_khoan).lay_theo_ma(ma_dh)


@router.put(
    "/{ma_dh}/cancel",
    response_model=DonHangPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Hủy đơn và hoàn kho (Admin)",
    responses={
        404: {"description": "Không tìm thấy đơn hàng"},
        409: {"description": "Đơn đã hủy hoặc không thể hoàn kho"},
    },
)
def huy_don_hang(
    ma_dh: str,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> DonHangPhanHoi:
    """Chuyển đơn sang CANCELLED và trả hàng về kho trong cùng giao dịch."""
    return DichVuDonHang(db, tai_khoan).huy_don_hang(ma_dh)
