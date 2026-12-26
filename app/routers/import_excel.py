"""Router (lớp Controller) cho chức năng Nhập dữ liệu theo lô từ file Excel."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import yeu_cau_admin
from app.models.lo_import import LoaiImportExcel, TrangThaiLoImport
from app.models.tai_khoan import TaiKhoan
from app.schemas.import_excel import (
    KetQuaImportSuperstorePhanHoi,
    LoImportChiTietPhanHoi,
    LoImportTomTatPhanHoi,
    XacNhanImportYeuCau,
    XemTruocImportPhanHoi,
    XemTruocSuperstorePhanHoi,
)
from app.services.import_excel import (
    KICH_THUOC_FILE_TOI_DA_BYTES,
    DichVuImportExcel,
)
from app.services.superstore_import import DichVuImportSuperstore
router = APIRouter(
    prefix="/api/imports",
    tags=["Nhập dữ liệu từ Excel (Batch Imports)"],
    responses={
        401: {"description": "Cần đăng nhập"},
        403: {"description": "Chỉ Admin được thực hiện chức năng import Excel"},
    },
)

_MEDIA_TYPE_XLSX = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


@router.get(
    "/templates/{loai_mau}",
    status_code=status.HTTP_200_OK,
    summary="Tải file Excel mẫu nhập sản phẩm mới hoặc nhập thêm hàng (Admin)",
)
def tai_file_excel_mau(
    loai_mau: Literal["products", "restock"],
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Trả trực tiếp file .xlsx mẫu gồm sheet dữ liệu và sheet hướng dẫn tiếng Việt."""
    loai_import = (
        LoaiImportExcel.TAO_SAN_PHAM
        if loai_mau == "products"
        else LoaiImportExcel.NHAP_THEM_HANG
    )
    ten_file, noi_dung = DichVuImportExcel(db).tao_file_mau(loai_import)
    return Response(
        content=noi_dung,
        media_type=_MEDIA_TYPE_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{ten_file}"'},
    )


@router.post(
    "/products/preview",
    response_model=XemTruocImportPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Upload, kiểm tra và xem trước lô nhập sản phẩm mới từ Excel (Admin)",
    responses={
        400: {"description": "Sai định dạng file hoặc vượt giới hạn dung lượng/số dòng"},
        409: {"description": "Mã lô đã được xác nhận trước đó"},
        422: {"description": "Cấu trúc cột hoặc dữ liệu trong file có lỗi theo dòng/cột"},
    },
)
async def xem_truoc_import_san_pham(
    file: UploadFile = File(..., description="File Excel .xlsx theo mẫu tạo sản phẩm mới"),
    ma_lo: str | None = Form(
        default=None, description="Mã lô tùy chọn (nếu bỏ trống hệ thống tự sinh)"
    ),
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XemTruocImportPhanHoi:
    """Kiểm tra toàn bộ dữ liệu sản phẩm mới mà chưa làm thay đổi bảng san_pham hay lich_su_kho."""
    noi_dung = await file.read(KICH_THUOC_FILE_TOI_DA_BYTES + 1)
    return DichVuImportExcel(db, tai_khoan).xem_truoc_file(
        loai_import=LoaiImportExcel.TAO_SAN_PHAM,
        ten_file=file.filename or "",
        noi_dung=noi_dung,
        ma_lo_tuy_chon=ma_lo,
    )


@router.post(
    "/restock/preview",
    response_model=XemTruocImportPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Upload, kiểm tra và xem trước lô nhập thêm hàng từ Excel (Admin)",
    responses={
        400: {"description": "Sai định dạng file hoặc vượt giới hạn dung lượng/số dòng"},
        409: {"description": "Mã lô đã được xác nhận trước đó"},
        422: {"description": "Cấu trúc cột hoặc dữ liệu trong file có lỗi theo dòng/cột"},
    },
)
async def xem_truoc_import_nhap_kho(
    file: UploadFile = File(..., description="File Excel .xlsx theo mẫu nhập thêm hàng"),
    ma_lo: str | None = Form(
        default=None, description="Mã lô tùy chọn (ví dụ: LO-01)"
    ),
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> XemTruocImportPhanHoi:
    """Kiểm tra mã sản phẩm và số lượng nhập thêm mà chưa cộng vào tồn kho."""
    noi_dung = await file.read(KICH_THUOC_FILE_TOI_DA_BYTES + 1)
    return DichVuImportExcel(db, tai_khoan).xem_truoc_file(
        loai_import=LoaiImportExcel.NHAP_THEM_HANG,
        ten_file=file.filename or "",
        noi_dung=noi_dung,
        ma_lo_tuy_chon=ma_lo,
    )


@router.post(
    "/superstore/preview",
    response_model=XemTruocSuperstorePhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Upload, kiểm tra và xem trước Dataset Superstore (Admin - Môi trường Superstore)",
    responses={
        400: {"description": "Sai định dạng .xlsx, file hỏng hoặc vượt giới hạn dung lượng"},
        403: {"description": "Chỉ Admin trong môi trường Superstore Local mới được phép thực hiện"},
        409: {"description": "Database Superstore đã có dữ liệu nghiệp vụ hoặc mã lô đã xác nhận"},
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
    noi_dung = await file.read()
    return DichVuImportSuperstore(db, tai_khoan).xem_truoc_file(
        ten_file=file.filename or "",
        noi_dung=noi_dung,
        ma_lo_tuy_chon=ma_lo,
    )


@router.post(
    "/superstore/{ma_lo}/confirm",
    response_model=KetQuaImportSuperstorePhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xác nhận nhập trọn vẹn Dataset Superstore đã xem trước (Admin - Môi trường Superstore)",
    responses={
        403: {"description": "Chỉ Admin trong môi trường Superstore Local mới được phép thực hiện"},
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


@router.post(
    "/{ma_lo}/confirm",
    response_model=LoImportChiTietPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Xác nhận thực thi một lô import đã xem trước (Admin)",
    responses={
        404: {"description": "Không tìm thấy mã lô"},
        409: {"description": "Lô đã nhập trước đó, sai mã băm hoặc tồn kho đã thay đổi"},
    },
)
def xac_nhan_lo_import(
    ma_lo: str,
    du_lieu: XacNhanImportYeuCau,
    tai_khoan: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LoImportChiTietPhanHoi:
    """Lưu trọn vẹn cả lô và ghi nhật ký kho trong 1 transaction; có lỗi sẽ hoàn tác toàn bộ."""
    return DichVuImportExcel(db, tai_khoan).xac_nhan_lo(ma_lo=ma_lo, du_lieu=du_lieu)


@router.get(
    "",
    response_model=list[LoImportTomTatPhanHoi],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu danh sách các lô import Excel (Admin)",
)
def lay_danh_sach_lo_import(
    loai_import: LoaiImportExcel | None = Query(default=None),
    trang_thai: TrangThaiLoImport | None = Query(default=None),
    bo_qua: int = Query(default=0, ge=0),
    gioi_han: int = Query(default=50, ge=1, le=200),
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> list[LoImportTomTatPhanHoi]:
    """Liệt kê các lô import mới nhất trước theo loại và trạng thái."""
    return DichVuImportExcel(db).lay_danh_sach(
        loai_import=loai_import,
        trang_thai=trang_thai,
        bo_qua=bo_qua,
        gioi_han=gioi_han,
    )


@router.get(
    "/{ma_lo}",
    response_model=LoImportChiTietPhanHoi,
    status_code=status.HTTP_200_OK,
    summary="Tra cứu chi tiết kết quả một lô import theo mã lô (Admin)",
    responses={404: {"description": "Không tìm thấy mã lô"}},
)
def xem_chi_tiet_lo_import(
    ma_lo: str,
    _: TaiKhoan = Depends(yeu_cau_admin),
    db: Session = Depends(get_db),
) -> LoImportChiTietPhanHoi:
    """Trả chi tiết lô import gồm trạng thái, lỗi (nếu có), kết quả thực thi và nhật ký kho."""
    return DichVuImportExcel(db).lay_theo_ma(ma_lo)
