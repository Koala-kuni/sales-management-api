"""Router (lớp Controller) cho chức năng Import Dataset Superstore và lịch sử các lô import."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.lo_import import TrangThaiLoImport
from app.models.tai_khoan import TaiKhoan
from app.schemas.import_excel import (
    KetQuaImportSuperstorePhanHoi,
    LoImportChiTietPhanHoi,
    LoImportTomTatPhanHoi,
    XacNhanImportYeuCau,
    XemTruocSuperstorePhanHoi,
)
from app.services.superstore_import import (
    KICH_THUOC_FILE_SUPERSTORE_TOI_DA_BYTES,
    DichVuImportSuperstore,
)

router = APIRouter(
    prefix="/api/imports",
    tags=["Nhập dữ liệu từ Excel (Batch Imports)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Chỉ Admin được thực hiện chức năng Import Dataset Superstore"},
    },
)


@router.post(
    "/superstore/preview",
    response_model=XemTruocSuperstorePhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Upload, kiểm tra và xem trước Dataset Superstore (Admin)",
    responses={
        400: {"description": "Sai định dạng .xlsx, file hỏng hoặc vượt giới hạn dung lượng"},
        403: {"description": "Chỉ Admin trên PostgreSQL Local hợp lệ mới được phép thực hiện"},
        409: {"description": "Database đã có dữ liệu nghiệp vụ hoặc mã lô đã xác nhận"},
        422: {"description": "Thiếu sheet, thiếu cột bắt buộc hoặc dữ liệu trong file có lỗi"},
    },
)
async def xem_truoc_import_superstore(
    file: UploadFile = File(..., description="File Dataset_Superstore.xlsx đầy đủ 6 sheet chuẩn"),
    ma_lo: str | None = Form(
        default=None, description="Mã lô tùy chọn (nếu bỏ trống hệ thống tự sinh)"
    ),
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XemTruocSuperstorePhanHoi:
    """Đọc, kiểm tra và tổng hợp thống kê dự kiến từ Dataset_Superstore.xlsx mà chưa ghi dữ liệu nghiệp vụ."""
    noi_dung = await file.read(KICH_THUOC_FILE_SUPERSTORE_TOI_DA_BYTES + 1)
    return DichVuImportSuperstore(db, tai_khoan).xem_truoc_file(
        ten_file=file.filename or "",
        noi_dung=noi_dung,
        ma_lo_tuy_chon=ma_lo,
    )


@router.post(
    "/superstore/{ma_lo}/confirm",
    response_model=KetQuaImportSuperstorePhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xác nhận nhập trọn vẹn Dataset Superstore đã xem trước (Admin)",
    responses={
        403: {"description": "Chỉ Admin trên PostgreSQL Local hợp lệ mới được phép thực hiện"},
        404: {"description": "Không tìm thấy mã lô import Superstore"},
        409: {"description": "Lô đã xác nhận, sai mã phiên/mã băm hoặc database đã có dữ liệu xung đột"},
    },
)
def xac_nhan_import_superstore(
    ma_lo: str,
    du_lieu: XacNhanImportYeuCau,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> KetQuaImportSuperstorePhanHoi:
    """Nhập toàn bộ 8 bảng nghiệp vụ và khởi tạo tồn đầu trong 1 transaction; lỗi sẽ rollback toàn bộ."""
    return DichVuImportSuperstore(db, tai_khoan).xac_nhan_lo(ma_lo=ma_lo, du_lieu=du_lieu)


@router.get(
    "",
    response_model=list[LoImportTomTatPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu lịch sử các lô Import Dataset Superstore (Admin)",
)
def lay_danh_sach_lo_import(
    trang_thai: TrangThaiLoImport | None = Query(default=None),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=200),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[LoImportTomTatPhanHoi]:
    """Liệt kê lịch sử các lô Import Superstore mới nhất trước theo trạng thái."""
    return DichVuImportSuperstore(db).lay_danh_sach(
        trang_thai=trang_thai,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_lo}",
    response_model=LoImportChiTietPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Tra cứu chi tiết kết quả một lô Import Dataset Superstore theo mã lô (Admin)",
    responses={404: {"description": "Không tìm thấy mã lô import Superstore"}},
)
def xem_chi_tiet_lo_import(
    ma_lo: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LoImportChiTietPhanHoi:
    """Trả chi tiết lô import Superstore gồm trạng thái, thống kê, lỗi (nếu có) và nhật ký kho."""
    return DichVuImportSuperstore(db).lay_theo_ma(ma_lo)
