"""Router (lớp Controller) quản lý Nhật ký biến động tồn kho, Thẻ kho và Kiểm kê."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.lich_su_kho import LoaiGiaoDichKho
from app.models.tai_khoan import TaiKhoan
from app.schemas.kho import (
    DieuChinhKhoPhanHoi,
    DieuChinhKhoYeuCau,
    KhoiTaoTonDauPhanHoi,
    KhoiTaoTonDauYeuCau,
    LichSuKhoPhanHoi,
    TheKhoPhanHoi,
)
from app.services.kho import DichVuKho

router = APIRouter(
    prefix="/api/inventory",
    tags=["Nhật ký biến động tồn kho (Inventory Ledger)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Chỉ Admin được thực hiện chức năng này"},
    },
)


@router.get(
    "/history",
    response_model=list[LichSuKhoPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu nhật ký biến động tồn kho theo bộ lọc (Admin)",
)
def tra_cuu_lich_su_kho(
    ma_sp: str | None = Query(default=None, max_length=20, description="Lọc theo mã sản phẩm"),
    loai_giao_dich: LoaiGiaoDichKho | None = Query(
        default=None, description="Lọc theo loại giao dịch kho"
    ),
    ma_nv: str | None = Query(default=None, max_length=20, description="Lọc theo mã nhân viên"),
    ma_dh: str | None = Query(default=None, max_length=20, description="Lọc theo mã đơn hàng"),
    ma_lo: str | None = Query(default=None, max_length=40, description="Lọc theo mã lô import"),
    tu_ngay: date | None = Query(default=None, description="Ngày bắt đầu (YYYY-MM-DD)"),
    den_ngay: date | None = Query(default=None, description="Ngày kết thúc (YYYY-MM-DD)"),
    sap_xep: Literal["asc", "desc"] = Query(
        default="desc", description="Thứ tự thời gian: asc (cũ trước) hoặc desc (mới trước)"
    ),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=200),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[LichSuKhoPhanHoi]:
    """Lịch sử kho là bất biến (chỉ đọc), không cho phép sửa hoặc xóa trực tiếp."""
    return DichVuKho(db).lay_danh_sach(
        ma_sp=ma_sp,
        loai_giao_dich=loai_giao_dich,
        ma_nv=ma_nv,
        ma_dh=ma_dh,
        ma_lo=ma_lo,
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        sap_xep=sap_xep,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/history/{ma_lich_su}",
    response_model=LichSuKhoPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem chi tiết một bản ghi lịch sử kho (Admin)",
    responses={404: {"description": "Không tìm thấy bản ghi lịch sử kho"}},
)
def xem_chi_tiet_lich_su_kho(
    ma_lich_su: int,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LichSuKhoPhanHoi:
    """Xem thông tin chi tiết một giao dịch tồn kho theo mã bản ghi."""
    return DichVuKho(db).lay_theo_ma(ma_lich_su)


@router.get(
    "/products/{ma_sp}/card",
    response_model=TheKhoPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xem thẻ kho chi tiết của một sản phẩm (Admin)",
    responses={
        400: {"description": "Khoảng thời gian lọc không hợp lệ"},
        404: {"description": "Không tìm thấy sản phẩm"},
    },
)
def xem_the_kho_san_pham(
    ma_sp: str,
    tu_ngay: date | None = Query(default=None, description="Ngày bắt đầu (YYYY-MM-DD)"),
    den_ngay: date | None = Query(default=None, description="Ngày kết thúc (YYYY-MM-DD)"),
    loai_giao_dich: LoaiGiaoDichKho | None = Query(
        default=None, description="Lọc các dòng hiển thị theo loại giao dịch"
    ),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=100, ge=1, le=500),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> TheKhoPhanHoi:
    """Trả về thẻ kho gồm số dư đầu kỳ, tổng nhập/xuất/hoàn/điều chỉnh và từng biến động."""
    return DichVuKho(db).lay_the_kho(
        ma_sp=ma_sp,
        tu_ngay=tu_ngay,
        den_ngay=den_ngay,
        loai_giao_dich=loai_giao_dich,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.post(
    "/adjustments",
    response_model=DieuChinhKhoPhanHoi,
    status_code=status.HTTP_201_CREATED,
    summary="Điều chỉnh tồn kho sau kiểm kê (Admin)",
    responses={
        400: {"description": "Không có chênh lệch để điều chỉnh"},
        404: {"description": "Không tìm thấy sản phẩm"},
        409: {"description": "Điều chỉnh làm tồn kho âm hoặc vượt giới hạn"},
    },
)
def dieu_chinh_ton_kho(
    du_lieu: DieuChinhKhoYeuCau,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> DieuChinhKhoPhanHoi:
    """Cập nhật số dư sau kiểm kê và ghi thêm giao dịch DIEU_CHINH kèm lý do."""
    return DichVuKho(db).dieu_chinh_ton_kho(du_lieu=du_lieu, ma_nv=tai_khoan.ma_nv)


@router.post(
    "/init-opening-stock",
    response_model=KhoiTaoTonDauPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Khởi tạo tồn đầu từ SanPham.ton_kho hiện tại (Admin)",
)
def khoi_tao_ton_dau(
    du_lieu: KhoiTaoTonDauYeuCau | None = None,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> KhoiTaoTonDauPhanHoi:
    """Ghi nhận tồn đầu cho các sản phẩm chưa có lịch sử; chạy lại sẽ không ghi trùng."""
    ghi_chu = du_lieu.ghi_chu if du_lieu is not None else None
    return DichVuKho(db).khoi_tao_ton_dau_hang_loat(
        ma_nv=tai_khoan.ma_nv,
        ghi_chu=ghi_chu,
    )
