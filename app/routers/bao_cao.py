"""Router (lớp Controller) cung cấp các API Báo cáo & Thống kê."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.tai_khoan import TaiKhoan
from app.schemas.bao_cao import (
    BaoCaoDoanhThuPhanHoi,
    DoanhThuLoaiSPPhanHoi,
    HieuSuatNhanVienPhanHoi,
    SanPhamBanChayPhanHoi,
)
from app.services.bao_cao import DichVuBaoCao

router = APIRouter(
    prefix="/api/reports",
    tags=["Báo cáo & Thống kê (Reports)"],
    responses={
        400: {"description": "Khoảng thời gian lọc không hợp lệ"},
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Chỉ Admin được xem báo cáo"},
    },
)


@router.get(
    "/revenue",
    response_model=BaoCaoDoanhThuPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Báo cáo doanh thu tổng quan và theo kỳ (Admin)",
)
def bao_cao_doanh_thu(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (định dạng YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (định dạng YYYY-MM-DD)"
    ),
    nhom_theo: Literal["day", "month", "year"] = Query(
        default="month", description="Nhóm chuỗi doanh thu theo day, month hoặc year"
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> BaoCaoDoanhThuPhanHoi:
    """Tính doanh thu các đơn COMPLETED, không cộng doanh thu đơn CANCELLED."""
    return DichVuBaoCao(db).thong_ke_doanh_thu(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        nhom_theo=nhom_theo,
    )


@router.get(
    "/employees",
    response_model=list[HieuSuatNhanVienPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Thống kê hiệu suất bán hàng theo nhân viên (Admin)",
)
def thong_ke_nhan_vien(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (định dạng YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (định dạng YYYY-MM-DD)"
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[HieuSuatNhanVienPhanHoi]:
    """Xếp hạng toàn bộ nhân viên theo doanh thu đơn COMPLETED giảm dần."""
    return DichVuBaoCao(db).thong_ke_hieu_suat_nhan_vien(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
    )


@router.get(
    "/top-products",
    response_model=list[SanPhamBanChayPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Top sản phẩm bán chạy nhất (Admin)",
)
def thong_ke_top_san_pham(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (định dạng YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (định dạng YYYY-MM-DD)"
    ),
    sap_xep_theo: Literal["doanh_thu", "so_luong"] = Query(
        default="doanh_thu", description="Tiêu chí xếp hạng: doanh_thu hoặc so_luong"
    ),
    gioi_han: int = Query(default=10, ge=1, le=50, description="Số sản phẩm cần lấy"),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[SanPhamBanChayPhanHoi]:
    """Lấy danh sách sản phẩm dẫn đầu về doanh thu hoặc sản lượng bán ra."""
    return DichVuBaoCao(db).thong_ke_top_san_pham(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        sap_xep_theo=sap_xep_theo,
        gioi_han=gioi_han,
    )


@router.get(
    "/categories",
    response_model=list[DoanhThuLoaiSPPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Thống kê doanh thu theo loại sản phẩm (Admin)",
)
def thong_ke_loai_san_pham(
    tu_ngay: date | None = Query(
        default=None, description="Ngày bắt đầu lọc (định dạng YYYY-MM-DD)"
    ),
    den_ngay: date | None = Query(
        default=None, description="Ngày kết thúc lọc (định dạng YYYY-MM-DD)"
    ),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[DoanhThuLoaiSPPhanHoi]:
    """Tổng hợp số đơn hàng, số lượng bán và doanh thu theo từng loại sản phẩm."""
    return DichVuBaoCao(db).thong_ke_theo_loai_sp(
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
    )