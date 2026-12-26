"""Router (lớp Controller) cho Báo cáo kho JSON và Xuất Báo cáo Excel (.xlsx)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.bao_cao_kho import BaoCaoKhoPhanHoi
from app.schemas.san_pham import TON_KHO_TOI_DA
from app.services.bao_cao_kho import DichVuBaoCaoKho
from app.services.xuat_excel import DichVuXuatBaoCaoExcel

router = APIRouter(
    prefix="/api/reports",
    tags=["Báo cáo & Thống kê (Reports)"],
    responses={
        400: {"description": "Khoảng thời gian lọc không hợp lệ hoặc thiếu dữ liệu kỳ"},
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Chỉ Admin được xem và xuất báo cáo"},
    },
)

_MEDIA_TYPE_XLSX = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


@router.get(
    "/inventory",
    response_model=BaoCaoKhoPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Báo cáo kho Xuất - Nhập - Tồn dạng JSON (Admin)",
    responses={
        404: {"description": "Không tìm thấy mã sản phẩm trong bộ lọc"},
        409: {"description": "Thiếu lịch sử tồn đầu để lập báo cáo kho"},
    },
)
def bao_cao_kho_json(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (YYYY-MM-DD)"
    ),
    ma_sp: str | None = Query(
        default=None,
        description="Lọc theo 1 hoặc nhiều mã sản phẩm (phân tách bằng dấu phẩy)",
    ),
    nguong_ton_thap: int = Query(
        default=10,
        ge=0,
        le=TON_KHO_TOI_DA,
        description="Ngưỡng lọc danh sách hàng tồn kho thấp",
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> BaoCaoKhoPhanHoi:
    """Dùng chung logic tính Xuất - Nhập - Tồn với file Excel báo cáo kho để dễ đối chiếu."""
    ds_ma_sp = DichVuBaoCaoKho.chuan_hoa_ds_ma_sp(ma_sp=ma_sp)
    return DichVuBaoCaoKho(db).tao_bao_cao_kho(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        ds_ma_sp=ds_ma_sp,
        nguong_ton_thap=nguong_ton_thap,
    )


@router.get(
    "/export/business",
    status_code=status.HTTP_200_OK,
    summary="Xuất file Excel Báo cáo kinh doanh gồm 4 sheet (Admin)",
)
def xuat_excel_bao_cao_kinh_doanh(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (YYYY-MM-DD)"
    ),
    gioi_han_top_sp: int = Query(
        default=20,
        ge=1,
        le=100,
        description="Số lượng sản phẩm bán chạy tối đa trong sheet Sản phẩm bán chạy",
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Tải trực tiếp file .xlsx gồm Tổng quan, Doanh thu theo ngày, Sản phẩm bán chạy, Hiệu suất nhân viên."""
    ten_file, noi_dung = DichVuXuatBaoCaoExcel(db).xuat_bao_cao_kinh_doanh(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        gioi_han_top_sp=gioi_han_top_sp,
    )
    return Response(
        content=noi_dung,
        media_type=_MEDIA_TYPE_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{ten_file}"'},
    )


@router.get(
    "/export/inventory",
    status_code=status.HTTP_200_OK,
    summary="Xuất file Excel Báo cáo kho gồm 3 sheet (Admin)",
    responses={
        404: {"description": "Không tìm thấy mã sản phẩm trong bộ lọc"},
        409: {"description": "Thiếu lịch sử tồn đầu để xuất báo cáo kho"},
    },
)
def xuat_excel_bao_cao_kho(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (YYYY-MM-DD)"
    ),
    ma_sp: str | None = Query(
        default=None,
        description="Lọc theo 1 hoặc nhiều mã sản phẩm (phân tách bằng dấu phẩy)",
    ),
    nguong_ton_thap: int = Query(
        default=10,
        ge=0,
        le=TON_KHO_TOI_DA,
        description="Ngưỡng cảnh báo cho sheet Hàng dưới ngưỡng tồn kho",
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Tải trực tiếp file .xlsx gồm Xuất nhập tồn, Nhật ký kho chi tiết, Hàng dưới ngưỡng tồn kho."""
    ds_ma_sp = DichVuBaoCaoKho.chuan_hoa_ds_ma_sp(ma_sp=ma_sp)
    ten_file, noi_dung = DichVuXuatBaoCaoExcel(db).xuat_bao_cao_kho(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        ds_ma_sp=ds_ma_sp,
        nguong_ton_thap=nguong_ton_thap,
    )
    return Response(
        content=noi_dung,
        media_type=_MEDIA_TYPE_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{ten_file}"'},
    )
