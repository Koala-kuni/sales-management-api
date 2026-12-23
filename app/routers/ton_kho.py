"""Router (lớp Controller) báo cáo tồn kho."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.san_pham import TON_KHO_TOI_DA, SanPhamPhanHoi
from app.services.san_pham import DichVuSanPham

router = APIRouter(prefix="/api/reports", tags=["Báo cáo & Thống kê (Reports)"])


@router.get(
    "/low-stock",
    response_model=list[SanPhamPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Xem sản phẩm tồn kho thấp (Admin)",
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Không đủ quyền"},
    },
)
def lay_ton_kho_thap(
    nguong: int = Query(..., ge=0, le=TON_KHO_TOI_DA, description="Mức tồn tối đa cần xem"),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=100),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[SanPhamPhanHoi]:
    """Lấy cả sản phẩm ngừng bán nếu số tồn nhỏ hơn hoặc bằng ngưỡng."""
    return DichVuSanPham(db).lay_ton_kho_thap(
        nguong=nguong,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )
