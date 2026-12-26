"""Dịch vụ đọc, kiểm tra, chuẩn hóa và nhập trọn vẹn Dataset Superstore vào database Superstore."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
import math
from pathlib import Path
import re
import time
from typing import Any
from uuid import uuid4
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.core.security import bam_mat_khau
from app.models.ctdh import ChiTietDonHang
from app.models.don_hang import DonHang
from app.models.khach_hang import KhachHang
from app.models.lich_su_kho import LichSuKho, LoaiGiaoDichKho, NguonTonDau
from app.models.lo_import import LoImport, LoaiImportExcel, TrangThaiLoImport
from app.models.loai_sp import LoaiSP
from app.models.nha_cung_cap import NhaCungCap
from app.models.nhan_vien import NhanVien
from app.models.san_pham import SanPham
from app.models.tai_khoan import TaiKhoan
from app.schemas.import_excel import (
    KetQuaImportSuperstorePhanHoi,
    LoImportChiTietPhanHoi,
    LoImportTomTatPhanHoi,
    LoiSuperstore,
    ThongKeSuperstore,
    XacNhanImportYeuCau,
    XemTruocSuperstorePhanHoi,
)
from app.services.base import DichVuCoSo
from app.services.kho import DichVuKho, chuan_hoa_utc

TY_GIA_VND = 26_000
KICH_THUOC_LO_SQL = 1_000
KICH_THUOC_FILE_SUPERSTORE_TOI_DA_BYTES = 25 * 1024 * 1024  # 25 MB
SO_DONG_SHEET_TOI_DA = 50_000
GIOI_HAN_LOI_TRA_VE = 200
SO_DONG_MAU_PREVIEW = 5

RE_MA_DINH_DANH = re.compile(r"^[^/\s]{1,20}$")
RE_MA_LO = re.compile(r"^[^/\s]{1,40}$")

# Ánh xạ mã nhân viên cũ (EMPxxx) -> (ma_nv mới, họ tên có dấu, email, sdt, chức vụ)
ANH_XA_NHAN_VIEN: dict[str, tuple[str, str, str, str, str]] = {
    "EMP001": ("NV001", "Nguyễn Văn An", "an.nv@superstore.vn", "0901000001", "Quản trị hệ thống"),
    "EMP002": ("NV002", "Trần Thị Bình", "binh.tt@superstore.vn", "0901000002", "Nhân viên bán hàng"),
    "EMP003": ("NV003", "Lê Văn Cường", "cuong.lv@superstore.vn", "0901000003", "Trưởng nhóm bán hàng"),
    "EMP004": ("NV004", "Phạm Thị Dung", "dung.pt@superstore.vn", "0901000004", "Trưởng nhóm bán hàng"),
    "EMP005": ("NV005", "Hoàng Văn Em", "em.hv@superstore.vn", "0901000005", "Nhân viên bán hàng"),
    "EMP006": ("NV006", "Võ Thị Phương", "phuong.vt@superstore.vn", "0901000006", "Trưởng nhóm bán hàng"),
    "EMP007": ("NV007", "Đặng Văn Gia", "gia.dv@superstore.vn", "0901000007", "Trưởng nhóm bán hàng"),
    "EMP008": ("NV008", "Bùi Thị Hoa", "hoa.bt@superstore.vn", "0901000008", "Nhân viên bán hàng"),
    "EMP009": ("NV009", "Dương Văn Khánh", "khanh.dv@superstore.vn", "0901000009", "Nhân viên bán hàng"),
    "EMP010": ("NV010", "Ngô Thị Lan", "lan.nt@superstore.vn", "0901000010", "Nhân viên bán hàng"),
    "EMP011": ("NV011", "Trương Văn Minh", "minh.tv@superstore.vn", "0901000011", "Nhân viên bán hàng"),
    "EMP012": ("NV012", "Lý Thị Nga", "nga.lt@superstore.vn", "0901000012", "Nhân viên bán hàng"),
    "EMP013": ("NV013", "Đỗ Văn Phong", "phong.dv@superstore.vn", "0901000013", "Nhân viên bán hàng"),
}

# Ánh xạ 3 nhóm Category trong Superstore -> 3 Nhà cung cấp
NHOM_HANG_TO_NCC: dict[str, str] = {
    "Furniture": "NCC001",
    "Nội thất": "NCC001",
    "Office Supplies": "NCC002",
    "Văn phòng phẩm": "NCC002",
    "Technology": "NCC003",
    "Công nghệ": "NCC003",
}

DS_NHA_CUNG_CAP: list[dict[str, Any]] = [
    {
        "ma_ncc": "NCC001",
        "ten_ncc": "Công ty Cổ phần Nội thất SuperStore",
        "email": "noithat@superstore-supply.vn",
        "sdt": "0283800001",
        "dia_chi": "Quận 7, TP. Hồ Chí Minh",
        "dang_hop_tac": True,
    },
    {
        "ma_ncc": "NCC002",
        "ten_ncc": "Công ty TNHH Văn phòng phẩm Toàn Cầu",
        "email": "vpp@toancau-supply.vn",
        "sdt": "0283800002",
        "dia_chi": "Thành phố Thủ Đức, TP. Hồ Chí Minh",
        "dang_hop_tac": True,
    },
    {
        "ma_ncc": "NCC003",
        "ten_ncc": "Công ty Cổ phần Thiết bị Công nghệ Việt",
        "email": "congnghe@viettech-supply.vn",
        "sdt": "0243800003",
        "dia_chi": "Quận Cầu Giấy, Hà Nội",
        "dang_hop_tac": True,
    },
]

SHEET_VA_COT_BAT_BUOC: dict[str, tuple[str, ...]] = {
    "Orders": ("Order ID", "Product ID", "Customer ID", "Category", "Quantity", "Sales", "Discount"),
    "LoaiSP": ("MaLoaiSP", "TenLoaiSP"),
    "NhanVien": ("MaNV", "Luong"),
    "SanPham": ("MaSP", "TenSP", "MaLoaiSP", "TonKho"),
    "KhachHang": ("MaKH", "TenKH"),
    "DonHang": ("MaDH", "NgayDH", "MaKH", "MaNV"),
}

_THU_MUC_STAGING_MAC_DINH = Path(__file__).resolve().parents[2] / ".superstore_staging"


@dataclass
class KetQuaPhanTichSuperstore:
    """Kết quả đọc, kiểm tra và chuẩn hóa toàn bộ workbook Dataset Superstore."""

    ds_nhan_vien: list[dict[str, Any]] = field(default_factory=list)
    ds_tai_khoan_meta: list[dict[str, Any]] = field(default_factory=list)
    ds_khach_hang: list[dict[str, Any]] = field(default_factory=list)
    ds_loai_sp: list[dict[str, Any]] = field(default_factory=list)
    ds_nha_cung_cap: list[dict[str, Any]] = field(default_factory=list)
    ds_san_pham: list[dict[str, Any]] = field(default_factory=list)
    ds_don_hang: list[dict[str, Any]] = field(default_factory=list)
    ds_ctdh: list[dict[str, Any]] = field(default_factory=list)
    thong_ke: ThongKeSuperstore = field(default_factory=ThongKeSuperstore)
    danh_sach_loi: list[LoiSuperstore] = field(default_factory=list)
    tong_so_loi: int = 0
    danh_sach_canh_bao: list[str] = field(default_factory=list)
    du_lieu_mau: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @property
    def hop_le(self) -> bool:
        return self.tong_so_loi == 0


def _them_loi(
    ket_qua: KetQuaPhanTichSuperstore,
    sheet: str,
    nguyen_nhan: str,
    dong: int | None = None,
    cot: str = "",
    gia_tri: Any = None,
) -> None:
    """Ghi nhận một lỗi kiểm tra dữ liệu (giới hạn số lỗi chi tiết để phản hồi gọn gàng)."""
    ket_qua.tong_so_loi += 1
    if len(ket_qua.danh_sach_loi) < GIOI_HAN_LOI_TRA_VE:
        ket_qua.danh_sach_loi.append(
            LoiSuperstore(
                sheet=sheet,
                dong=dong,
                cot=cot,
                gia_tri=gia_tri,
                nguyen_nhan=nguyen_nhan,
            )
        )


def _chuoi_sach(gia_tri: Any) -> str:
    if gia_tri is None:
        return ""
    return str(gia_tri).strip()


def _doc_so_nguyen(gia_tri: Any) -> tuple[int | None, str | None]:
    if gia_tri is None or (isinstance(gia_tri, str) and gia_tri.strip() == ""):
        return None, "Giá trị không được để trống."
    if isinstance(gia_tri, bool):
        return None, "Giá trị phải là số nguyên, không chấp nhận kiểu boolean."
    if isinstance(gia_tri, (datetime, date)):
        return None, "Giá trị phải là số nguyên, không chấp nhận kiểu ngày tháng."
    if isinstance(gia_tri, int):
        return gia_tri, None
    if isinstance(gia_tri, float):
        if math.isnan(gia_tri) or math.isinf(gia_tri) or not gia_tri.is_integer():
            return None, "Giá trị phải là số nguyên hợp lệ."
        return int(gia_tri), None
    if isinstance(gia_tri, str):
        s = gia_tri.strip()
        if re.fullmatch(r"[+-]?\d+", s):
            return int(s), None
        return None, "Giá trị phải là số nguyên hợp lệ."
    return None, "Kiểu dữ liệu không hợp lệ, yêu cầu số nguyên."


def _doc_so_thuc(gia_tri: Any) -> tuple[float | None, str | None]:
    if gia_tri is None or (isinstance(gia_tri, str) and gia_tri.strip() == ""):
        return None, "Giá trị không được để trống."
    if isinstance(gia_tri, bool):
        return None, "Giá trị phải là số, không chấp nhận kiểu boolean."
    if isinstance(gia_tri, (datetime, date)):
        return None, "Giá trị phải là số, không chấp nhận kiểu ngày tháng."
    if isinstance(gia_tri, (int, float, Decimal)):
        so = float(gia_tri)
        if math.isnan(so) or math.isinf(so):
            return None, "Giá trị số không hợp lệ (NaN/Inf)."
        return so, None
    if isinstance(gia_tri, str):
        try:
            so = float(gia_tri.strip())
        except ValueError:
            return None, "Giá trị phải là số hợp lệ."
        if math.isnan(so) or math.isinf(so):
            return None, "Giá trị số không hợp lệ."
        return so, None
    return None, "Kiểu dữ liệu không hợp lệ, yêu cầu số."


def _doc_ngay_utc(gia_tri: Any) -> tuple[datetime | None, str | None]:
    if gia_tri is None or (isinstance(gia_tri, str) and gia_tri.strip() == ""):
        return None, "Ngày đơn hàng không được để trống."
    if isinstance(gia_tri, datetime):
        return (
            gia_tri.replace(tzinfo=timezone.utc)
            if gia_tri.tzinfo is None
            else gia_tri.astimezone(timezone.utc)
        ), None
    if isinstance(gia_tri, date):
        return datetime(gia_tri.year, gia_tri.month, gia_tri.day, tzinfo=timezone.utc), None
    if isinstance(gia_tri, str):
        chuoi = gia_tri.strip()
        try:
            dt = datetime.fromisoformat(chuoi)
        except ValueError:
            for dinh_dang in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"):
                try:
                    dt = datetime.strptime(chuoi, dinh_dang)
                    break
                except ValueError:
                    continue
            else:
                return None, "Định dạng ngày đơn hàng không hợp lệ."
        return (
            dt.replace(tzinfo=timezone.utc)
            if dt.tzinfo is None
            else dt.astimezone(timezone.utc)
        ), None
    return None, "Kiểu dữ liệu ngày đơn hàng không hợp lệ."


def _doc_sheet_co_so_dong(
    wb: openpyxl.Workbook,
    ten_sheet: str,
    cot_bat_buoc: tuple[str, ...],
    ket_qua: KetQuaPhanTichSuperstore,
) -> list[tuple[int, dict[str, Any]]]:
    """Đọc toàn bộ dòng dữ liệu của 1 sheet kèm số dòng Excel và kiểm tra đủ cột bắt buộc."""
    ws = wb[ten_sheet]
    iter_dong = ws.iter_rows(values_only=True)
    dong_tieu_de = next(iter_dong, None)
    if dong_tieu_de is None:
        _them_loi(
            ket_qua,
            sheet=ten_sheet,
            dong=1,
            nguyen_nhan=f"Sheet '{ten_sheet}' không có dòng tiêu đề cột.",
        )
        return []

    tieu_de = [_chuoi_sach(cot) for cot in dong_tieu_de]
    tap_cot = set(tieu_de)
    cot_thieu = [cot for cot in cot_bat_buoc if cot not in tap_cot]
    if cot_thieu:
        _them_loi(
            ket_qua,
            sheet=ten_sheet,
            dong=1,
            cot=", ".join(cot_thieu),
            nguyen_nhan=f"Sheet '{ten_sheet}' thiếu cột bắt buộc: {', '.join(cot_thieu)}.",
        )
        return []

    cac_dong: list[tuple[int, dict[str, Any]]] = []
    for so_dong, gia_tri_dong in enumerate(iter_dong, start=2):
        if not any(o is not None and (not isinstance(o, str) or o.strip() != "") for o in gia_tri_dong):
            continue
        if len(cac_dong) >= SO_DONG_SHEET_TOI_DA:
            _them_loi(
                ket_qua,
                sheet=ten_sheet,
                dong=so_dong,
                nguyen_nhan=(
                    f"Sheet '{ten_sheet}' vượt quá giới hạn tối đa "
                    f"{SO_DONG_SHEET_TOI_DA:,} dòng dữ liệu."
                ),
            )
            break
        ban_ghi = {
            tieu_de[i]: (gia_tri_dong[i] if i < len(gia_tri_dong) else None)
            for i in range(len(tieu_de))
            if tieu_de[i]
        }
        cac_dong.append((so_dong, ban_ghi))

    if not cac_dong:
        _them_loi(
            ket_qua,
            sheet=ten_sheet,
            nguyen_nhan=f"Sheet '{ten_sheet}' không có dòng dữ liệu nào.",
        )
    return cac_dong


def phan_tich_va_chuan_hoa_superstore(
    noi_dung: bytes,
    ten_file: str,
) -> KetQuaPhanTichSuperstore:
    """Đọc, kiểm tra toàn diện và chuẩn hóa workbook Dataset_Superstore.xlsx thành 8 danh sách bản ghi."""
    if not ten_file or not ten_file.lower().endswith(".xlsx"):
        raise LoiNghiepVu(
            "Định dạng file không hợp lệ. Chỉ chấp nhận file Excel có đuôi .xlsx.",
            ma_loi_http=400,
        )
    if not noi_dung:
        raise LoiNghiepVu("File tải lên đang rỗng.", ma_loi_http=400)
    if len(noi_dung) > KICH_THUOC_FILE_SUPERSTORE_TOI_DA_BYTES:
        raise LoiNghiepVu(
            f"Dung lượng file vượt quá giới hạn tối đa "
            f"({KICH_THUOC_FILE_SUPERSTORE_TOI_DA_BYTES // (1024 * 1024)} MB).",
            ma_loi_http=400,
        )

    try:
        wb = openpyxl.load_workbook(io.BytesIO(noi_dung), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, OSError, KeyError, ValueError) as loi:
        raise LoiNghiepVu(
            "Không thể đọc file Excel. File có thể bị hỏng hoặc không đúng chuẩn .xlsx.",
            ma_loi_http=400,
        ) from loi

    ket_qua = KetQuaPhanTichSuperstore()
    try:
        sheet_hien_co = set(wb.sheetnames)
        sheet_thieu = [s for s in SHEET_VA_COT_BAT_BUOC if s not in sheet_hien_co]
        if sheet_thieu:
            for s in sheet_thieu:
                _them_loi(
                    ket_qua,
                    sheet=s,
                    nguyen_nhan=(
                        f"Thiếu sheet bắt buộc '{s}'. "
                        f"Dataset Superstore yêu cầu đủ 6 sheet: {', '.join(SHEET_VA_COT_BAT_BUOC)}."
                    ),
                )
            return ket_qua

        orders_rows = _doc_sheet_co_so_dong(wb, "Orders", SHEET_VA_COT_BAT_BUOC["Orders"], ket_qua)
        lsp_rows = _doc_sheet_co_so_dong(wb, "LoaiSP", SHEET_VA_COT_BAT_BUOC["LoaiSP"], ket_qua)
        nv_rows = _doc_sheet_co_so_dong(wb, "NhanVien", SHEET_VA_COT_BAT_BUOC["NhanVien"], ket_qua)
        sp_rows = _doc_sheet_co_so_dong(wb, "SanPham", SHEET_VA_COT_BAT_BUOC["SanPham"], ket_qua)
        kh_rows = _doc_sheet_co_so_dong(wb, "KhachHang", SHEET_VA_COT_BAT_BUOC["KhachHang"], ket_qua)
        dh_rows = _doc_sheet_co_so_dong(wb, "DonHang", SHEET_VA_COT_BAT_BUOC["DonHang"], ket_qua)
    finally:
        wb.close()

    # Nếu thiếu cột bắt buộc hoặc sheet rỗng, dừng sớm để tránh phát sinh hàng nghìn lỗi dây chuyền
    if ket_qua.tong_so_loi > 0:
        return ket_qua

    # 1. Kiểm tra & chuẩn hóa Nhân viên (EMP001..EMP013 -> NV001..NV013)
    ds_nhan_vien: list[dict[str, Any]] = []
    tap_ma_nv_cu: set[str] = set()
    tap_ma_nv_moi: set[str] = set()
    for so_dong, dong in nv_rows:
        ma_cu = _chuoi_sach(dong.get("MaNV"))
        if not ma_cu:
            _them_loi(ket_qua, "NhanVien", "Mã nhân viên không được để trống.", so_dong, "MaNV", dong.get("MaNV"))
            continue
        if ma_cu in tap_ma_nv_cu:
            _them_loi(ket_qua, "NhanVien", f"Mã nhân viên '{ma_cu}' bị trùng trong sheet NhanVien.", so_dong, "MaNV", ma_cu)
            continue
        if ma_cu not in ANH_XA_NHAN_VIEN:
            _them_loi(
                ket_qua,
                "NhanVien",
                f"Mã nhân viên '{ma_cu}' không thuộc danh sách chuẩn EMP001..EMP013.",
                so_dong,
                "MaNV",
                ma_cu,
            )
            continue
        luong, loi_luong = _doc_so_nguyen(dong.get("Luong"))
        if loi_luong is not None or luong is None or luong < 0:
            _them_loi(
                ket_qua,
                "NhanVien",
                loi_luong or "Lương cơ bản không được âm.",
                so_dong,
                "Luong",
                dong.get("Luong"),
            )
            continue
        tap_ma_nv_cu.add(ma_cu)
        ma_nv, ho_ten, email, sdt, chuc_vu = ANH_XA_NHAN_VIEN[ma_cu]
        tap_ma_nv_moi.add(ma_nv)
        ds_nhan_vien.append(
            {
                "ma_nv": ma_nv,
                "ho_ten": ho_ten,
                "email": email,
                "sdt": sdt,
                "chuc_vu": chuc_vu,
                "luong_cb": Decimal(str(luong)),
                "dang_lam_viec": True,
            }
        )

    # 2. Chuẩn bị metadata tài khoản: NV001 (ADMIN), NV002..NV012 (STAFF), chừa NV013 cho /register
    ds_tai_khoan_meta: list[dict[str, Any]] = []
    if "NV001" in tap_ma_nv_moi:
        ds_tai_khoan_meta.append(
            {
                "ma_tk": "TK001",
                "ten_dang_nhap": "admin_01",
                "vai_tro": "ADMIN",
                "dang_hoat_dong": True,
                "ma_nv": "NV001",
            }
        )
    for stt in range(2, 13):
        ma_nv = f"NV{stt:03d}"
        if ma_nv in tap_ma_nv_moi:
            ds_tai_khoan_meta.append(
                {
                    "ma_tk": f"TK{stt:03d}",
                    "ten_dang_nhap": f"staff_{stt - 1:02d}",
                    "vai_tro": "STAFF",
                    "dang_hoat_dong": True,
                    "ma_nv": ma_nv,
                }
            )

    # 3. Kiểm tra & chuẩn hóa Loại sản phẩm (LSP1..LSP17 -> LSP01..LSP17)
    anh_xa_loai_sp: dict[str, str] = {}
    tap_ma_loai_moi: set[str] = set()
    ds_loai_sp: list[dict[str, Any]] = []
    for so_dong, dong in lsp_rows:
        ma_cu = _chuoi_sach(dong.get("MaLoaiSP"))
        ten_loai = " ".join(_chuoi_sach(dong.get("TenLoaiSP")).split())
        if not ma_cu:
            _them_loi(ket_qua, "LoaiSP", "Mã loại sản phẩm không được để trống.", so_dong, "MaLoaiSP", dong.get("MaLoaiSP"))
            continue
        chu_so = re.sub(r"\D", "", ma_cu)
        if not chu_so:
            _them_loi(
                ket_qua,
                "LoaiSP",
                f"Mã loại sản phẩm '{ma_cu}' không đúng định dạng (ví dụ: LSP1..LSP17).",
                so_dong,
                "MaLoaiSP",
                ma_cu,
            )
            continue
        ma_moi = f"LSP{int(chu_so):02d}"
        if ma_cu in anh_xa_loai_sp or ma_moi in tap_ma_loai_moi:
            _them_loi(
                ket_qua,
                "LoaiSP",
                f"Mã loại sản phẩm '{ma_cu}' (chuẩn hóa '{ma_moi}') bị trùng lặp.",
                so_dong,
                "MaLoaiSP",
                ma_cu,
            )
            continue
        if not ten_loai:
            _them_loi(ket_qua, "LoaiSP", "Tên loại sản phẩm không được để trống.", so_dong, "TenLoaiSP", dong.get("TenLoaiSP"))
            continue
        anh_xa_loai_sp[ma_cu] = ma_moi
        tap_ma_loai_moi.add(ma_moi)
        mo_ta = _chuoi_sach(dong.get("MoTa")) or None
        ds_loai_sp.append(
            {
                "ma_loai_sp": ma_moi,
                "ten_loai_sp": ten_loai[:100],
                "mo_ta": mo_ta,
            }
        )

    # 4. Kiểm tra Khách hàng (793 dòng)
    tap_ma_kh: set[str] = set()
    ds_kh_tho: list[tuple[str, str]] = []
    for so_dong, dong in kh_rows:
        ma_kh = _chuoi_sach(dong.get("MaKH"))
        ten_kh = " ".join(_chuoi_sach(dong.get("TenKH")).split())
        if not ma_kh or not RE_MA_DINH_DANH.match(ma_kh):
            _them_loi(
                ket_qua,
                "KhachHang",
                "Mã khách hàng không hợp lệ (không rỗng, tối đa 20 ký tự, không chứa khoảng trắng hoặc '/').",
                so_dong,
                "MaKH",
                dong.get("MaKH"),
            )
            continue
        if ma_kh in tap_ma_kh:
            _them_loi(ket_qua, "KhachHang", f"Mã khách hàng '{ma_kh}' bị trùng lặp.", so_dong, "MaKH", ma_kh)
            continue
        if not ten_kh:
            _them_loi(ket_qua, "KhachHang", "Tên khách hàng không được để trống.", so_dong, "TenKH", dong.get("TenKH"))
            continue
        tap_ma_kh.add(ma_kh)
        ds_kh_tho.append((ma_kh, ten_kh[:100]))

    # 5. Kiểm tra Sản phẩm (1,862 dòng)
    tap_ma_sp: set[str] = set()
    dong_san_pham: dict[str, int] = {}
    ds_sp_tho: list[dict[str, Any]] = []
    for so_dong, dong in sp_rows:
        ma_sp = _chuoi_sach(dong.get("MaSP"))
        ten_sp = " ".join(_chuoi_sach(dong.get("TenSP")).split())
        ma_loai_cu = _chuoi_sach(dong.get("MaLoaiSP"))
        if not ma_sp or not RE_MA_DINH_DANH.match(ma_sp):
            _them_loi(
                ket_qua,
                "SanPham",
                "Mã sản phẩm không hợp lệ (không rỗng, tối đa 20 ký tự, không chứa khoảng trắng hoặc '/').",
                so_dong,
                "MaSP",
                dong.get("MaSP"),
            )
            continue
        if ma_sp in tap_ma_sp:
            _them_loi(ket_qua, "SanPham", f"Mã sản phẩm '{ma_sp}' bị trùng lặp.", so_dong, "MaSP", ma_sp)
            continue
        if not ten_sp:
            _them_loi(ket_qua, "SanPham", "Tên sản phẩm không được để trống.", so_dong, "TenSP", dong.get("TenSP"))
            continue
        if ma_loai_cu not in anh_xa_loai_sp:
            _them_loi(
                ket_qua,
                "SanPham",
                f"Mã loại sản phẩm '{ma_loai_cu}' không tồn tại trong sheet LoaiSP.",
                so_dong,
                "MaLoaiSP",
                dong.get("MaLoaiSP"),
            )
            continue
        ton_kho, loi_ton = _doc_so_nguyen(dong.get("TonKho"))
        if loi_ton is not None or ton_kho is None or ton_kho < 0:
            _them_loi(
                ket_qua,
                "SanPham",
                loi_ton or "Tồn kho phải lớn hơn hoặc bằng 0.",
                so_dong,
                "TonKho",
                dong.get("TonKho"),
            )
            continue
        tap_ma_sp.add(ma_sp)
        dong_san_pham[ma_sp] = so_dong
        ds_sp_tho.append(
            {
                "ma_sp": ma_sp,
                "ten_sp": ten_sp[:255],
                "ma_loai_sp": anh_xa_loai_sp[ma_loai_cu],
                "ton_kho": ton_kho,
            }
        )

    # 6. Kiểm tra Đơn hàng (5,009 dòng)
    tap_ma_dh: set[str] = set()
    dong_don_hang: dict[str, int] = {}
    ds_dh_tho: list[dict[str, Any]] = []
    for so_dong, dong in dh_rows:
        ma_dh = _chuoi_sach(dong.get("MaDH"))
        ma_kh = _chuoi_sach(dong.get("MaKH"))
        ma_nv_cu = _chuoi_sach(dong.get("MaNV"))
        if not ma_dh or not RE_MA_DINH_DANH.match(ma_dh):
            _them_loi(
                ket_qua,
                "DonHang",
                "Mã đơn hàng không hợp lệ (không rỗng, tối đa 20 ký tự, không chứa khoảng trắng hoặc '/').",
                so_dong,
                "MaDH",
                dong.get("MaDH"),
            )
            continue
        if ma_dh in tap_ma_dh:
            _them_loi(ket_qua, "DonHang", f"Mã đơn hàng '{ma_dh}' bị trùng lặp.", so_dong, "MaDH", ma_dh)
            continue
        ngay_dh_utc, loi_ngay = _doc_ngay_utc(dong.get("NgayDH"))
        if loi_ngay is not None or ngay_dh_utc is None:
            _them_loi(ket_qua, "DonHang", loi_ngay or "Ngày đơn hàng không hợp lệ.", so_dong, "NgayDH", dong.get("NgayDH"))
            continue
        if ma_kh not in tap_ma_kh:
            _them_loi(
                ket_qua,
                "DonHang",
                f"Mã khách hàng '{ma_kh}' không tồn tại trong sheet KhachHang.",
                so_dong,
                "MaKH",
                dong.get("MaKH"),
            )
            continue
        if ma_nv_cu not in tap_ma_nv_cu:
            _them_loi(
                ket_qua,
                "DonHang",
                f"Mã nhân viên '{ma_nv_cu}' không tồn tại trong sheet NhanVien.",
                so_dong,
                "MaNV",
                dong.get("MaNV"),
            )
            continue
        tap_ma_dh.add(ma_dh)
        dong_don_hang[ma_dh] = so_dong
        ds_dh_tho.append(
            {
                "ma_dh": ma_dh,
                "ngay_dh": ngay_dh_utc,
                "ma_kh": ma_kh,
                "ma_nv": ANH_XA_NHAN_VIEN[ma_nv_cu][0],
            }
        )

    # 7. Kiểm tra & tổng hợp sheet Orders (9,994 dòng gốc -> 9,986 dòng CTDH sau gộp)
    sp_ma_ncc: dict[str, str] = {}
    sp_gia_goc_usd: dict[str, list[float]] = defaultdict(list)
    kh_dia_chi: dict[str, str | None] = {}
    ctdh_gop: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"so_luong": 0, "sales_usd": 0.0}
    )
    so_dong_gop_trung = 0

    for so_dong, dong in orders_rows:
        ma_dh = _chuoi_sach(dong.get("Order ID"))
        ma_sp = _chuoi_sach(dong.get("Product ID"))
        ma_kh = _chuoi_sach(dong.get("Customer ID"))
        nhom_hang = _chuoi_sach(dong.get("Category"))

        co_loi_dong = False
        if not ma_dh or ma_dh not in tap_ma_dh:
            _them_loi(
                ket_qua,
                "Orders",
                f"Order ID '{ma_dh}' không tồn tại trong sheet DonHang.",
                so_dong,
                "Order ID",
                dong.get("Order ID"),
            )
            co_loi_dong = True
        if not ma_sp or ma_sp not in tap_ma_sp:
            _them_loi(
                ket_qua,
                "Orders",
                f"Product ID '{ma_sp}' không tồn tại trong sheet SanPham.",
                so_dong,
                "Product ID",
                dong.get("Product ID"),
            )
            co_loi_dong = True
        if not ma_kh or ma_kh not in tap_ma_kh:
            _them_loi(
                ket_qua,
                "Orders",
                f"Customer ID '{ma_kh}' không tồn tại trong sheet KhachHang.",
                so_dong,
                "Customer ID",
                dong.get("Customer ID"),
            )
            co_loi_dong = True
        if nhom_hang not in NHOM_HANG_TO_NCC:
            _them_loi(
                ket_qua,
                "Orders",
                f"Nhóm hàng (Category) '{nhom_hang}' không hợp lệ; chỉ chấp nhận: {', '.join(NHOM_HANG_TO_NCC)}.",
                so_dong,
                "Category",
                dong.get("Category"),
            )
            co_loi_dong = True

        so_luong, loi_sl = _doc_so_nguyen(dong.get("Quantity"))
        if loi_sl is not None or so_luong is None or so_luong <= 0:
            _them_loi(
                ket_qua,
                "Orders",
                loi_sl or "Số lượng (Quantity) phải lớn hơn 0.",
                so_dong,
                "Quantity",
                dong.get("Quantity"),
            )
            co_loi_dong = True

        sales_usd, loi_sales = _doc_so_thuc(dong.get("Sales"))
        if loi_sales is not None or sales_usd is None or sales_usd < 0:
            _them_loi(
                ket_qua,
                "Orders",
                loi_sales or "Doanh số (Sales) không được âm.",
                so_dong,
                "Sales",
                dong.get("Sales"),
            )
            co_loi_dong = True

        chiet_khau, loi_ck = _doc_so_thuc(dong.get("Discount"))
        if loi_ck is not None or chiet_khau is None or chiet_khau < 0 or chiet_khau > 1:
            _them_loi(
                ket_qua,
                "Orders",
                loi_ck or "Chiết khấu (Discount) phải nằm trong đoạn [0, 1].",
                so_dong,
                "Discount",
                dong.get("Discount"),
            )
            co_loi_dong = True

        if co_loi_dong:
            continue

        assert so_luong is not None and sales_usd is not None and chiet_khau is not None
        sp_ma_ncc[ma_sp] = NHOM_HANG_TO_NCC[nhom_hang]
        gia_goc_usd = (
            sales_usd / (so_luong * (1.0 - chiet_khau))
            if chiet_khau < 1.0
            else (sales_usd / so_luong)
        )
        sp_gia_goc_usd[ma_sp].append(gia_goc_usd)

        if ma_kh not in kh_dia_chi:
            cac_phan = [
                _chuoi_sach(dong.get(cot))
                for cot in ("City", "State", "Country")
                if _chuoi_sach(dong.get(cot))
            ]
            kh_dia_chi[ma_kh] = ", ".join(cac_phan)[:255] if cac_phan else None

        khoa = (ma_dh, ma_sp)
        if khoa in ctdh_gop:
            so_dong_gop_trung += 1
        ctdh_gop[khoa]["so_luong"] += so_luong
        ctdh_gop[khoa]["sales_usd"] += sales_usd

    if so_dong_gop_trung > 0:
        ket_qua.danh_sach_canh_bao.append(
            f"Đã tự động gộp {so_dong_gop_trung} dòng trùng cặp (Order ID, Product ID) trong sheet Orders "
            f"({len(orders_rows):,} dòng gốc → {len(ctdh_gop):,} dòng chi tiết đơn hàng)."
        )

    # Kiểm tra sản phẩm nào thiếu thông tin giá/NCC từ sheet Orders
    ds_san_pham: list[dict[str, Any]] = []
    for sp in ds_sp_tho:
        ma_sp = sp["ma_sp"]
        if ma_sp not in sp_gia_goc_usd or ma_sp not in sp_ma_ncc:
            _them_loi(
                ket_qua,
                "SanPham",
                f"Sản phẩm '{ma_sp}' không xuất hiện trong sheet Orders nên không xác định được đơn giá và nhà cung cấp.",
                dong_san_pham.get(ma_sp),
                "MaSP",
                ma_sp,
            )
            continue
        ds_gia = sorted(sp_gia_goc_usd[ma_sp])
        gia_trung_vi_usd = ds_gia[len(ds_gia) // 2]
        don_gia_vnd = max(1, round(gia_trung_vi_usd * TY_GIA_VND))
        ds_san_pham.append(
            {
                "ma_sp": ma_sp,
                "ten_sp": sp["ten_sp"],
                "ma_loai_sp": sp["ma_loai_sp"],
                "ma_ncc": sp_ma_ncc[ma_sp],
                "don_gia": Decimal(str(don_gia_vnd)),
                "ton_kho": sp["ton_kho"],
                "dang_kinh_doanh": True,
            }
        )

    # Chuẩn hóa CTDH & tính tổng tiền từng đơn hàng
    ds_ctdh: list[dict[str, Any]] = []
    tong_tien_don_hang: dict[str, int] = defaultdict(int)
    for (ma_dh, ma_sp), thong_tin in ctdh_gop.items():
        so_luong = int(thong_tin["so_luong"])
        don_gia_ban_vnd = max(1, round((thong_tin["sales_usd"] / so_luong) * TY_GIA_VND))
        ds_ctdh.append(
            {
                "ma_dh": ma_dh,
                "ma_sp": ma_sp,
                "so_luong": so_luong,
                "don_gia": Decimal(str(don_gia_ban_vnd)),
            }
        )
        tong_tien_don_hang[ma_dh] += so_luong * don_gia_ban_vnd

    # Chuẩn hóa Đơn hàng và kiểm tra đơn không có chi tiết
    ds_don_hang: list[dict[str, Any]] = []
    for dh in ds_dh_tho:
        ma_dh = dh["ma_dh"]
        if ma_dh not in tong_tien_don_hang:
            _them_loi(
                ket_qua,
                "DonHang",
                f"Đơn hàng '{ma_dh}' không có dòng chi tiết tương ứng trong sheet Orders.",
                dong_don_hang.get(ma_dh),
                "MaDH",
                ma_dh,
            )
            continue
        ds_don_hang.append(
            {
                "ma_dh": ma_dh,
                "ngay_dh": dh["ngay_dh"],
                "thanh_tien": Decimal(str(tong_tien_don_hang[ma_dh])),
                "ma_kh": dh["ma_kh"],
                "ma_nv": dh["ma_nv"],
                "trang_thai": "COMPLETED",
                "ngay_huy": None,
            }
        )

    # Chuẩn hóa Khách hàng kèm địa chỉ lấy từ Orders
    ds_khach_hang: list[dict[str, Any]] = [
        {
            "ma_kh": ma_kh,
            "ho_ten": ten_kh,
            "sdt": None,
            "email": None,
            "dia_chi": kh_dia_chi.get(ma_kh),
        }
        for ma_kh, ten_kh in ds_kh_tho
    ]

    ds_nha_cung_cap = [dict(ncc) for ncc in DS_NHA_CUNG_CAP]

    ngay_bat_dau = (
        min(dh["ngay_dh"] for dh in ds_don_hang).date().isoformat() if ds_don_hang else None
    )
    ngay_ket_thuc = (
        max(dh["ngay_dh"] for dh in ds_don_hang).date().isoformat() if ds_don_hang else None
    )

    ket_qua.ds_nhan_vien = ds_nhan_vien
    ket_qua.ds_tai_khoan_meta = ds_tai_khoan_meta
    ket_qua.ds_khach_hang = ds_khach_hang
    ket_qua.ds_loai_sp = ds_loai_sp
    ket_qua.ds_nha_cung_cap = ds_nha_cung_cap
    ket_qua.ds_san_pham = ds_san_pham
    ket_qua.ds_don_hang = ds_don_hang
    ket_qua.ds_ctdh = ds_ctdh
    ket_qua.thong_ke = ThongKeSuperstore(
        nhan_vien=len(ds_nhan_vien),
        tai_khoan=len(ds_tai_khoan_meta),
        khach_hang=len(ds_khach_hang),
        loai_san_pham=len(ds_loai_sp),
        nha_cung_cap=len(ds_nha_cung_cap),
        san_pham=len(ds_san_pham),
        don_hang=len(ds_don_hang),
        chi_tiet_don_hang=len(ds_ctdh),
        ton_dau=len(ds_san_pham),
        tong_ton_kho=sum(sp["ton_kho"] for sp in ds_san_pham),
        tong_doanh_thu=sum(int(dh["thanh_tien"]) for dh in ds_don_hang),
        ngay_bat_dau=ngay_bat_dau,
        ngay_ket_thuc=ngay_ket_thuc,
        ty_gia_vnd=TY_GIA_VND,
    )
    ket_qua.du_lieu_mau = {
        "san_pham": [
            {
                "ma_sp": sp["ma_sp"],
                "ten_sp": sp["ten_sp"],
                "ma_loai_sp": sp["ma_loai_sp"],
                "ma_ncc": sp["ma_ncc"],
                "don_gia": int(sp["don_gia"]),
                "ton_kho": sp["ton_kho"],
            }
            for sp in ds_san_pham[:SO_DONG_MAU_PREVIEW]
        ],
        "khach_hang": [
            {
                "ma_kh": kh["ma_kh"],
                "ho_ten": kh["ho_ten"],
                "dia_chi": kh["dia_chi"],
            }
            for kh in ds_khach_hang[:SO_DONG_MAU_PREVIEW]
        ],
        "don_hang": [
            {
                "ma_dh": dh["ma_dh"],
                "ngay_dh": dh["ngay_dh"].date().isoformat(),
                "ma_kh": dh["ma_kh"],
                "ma_nv": dh["ma_nv"],
                "thanh_tien": int(dh["thanh_tien"]),
                "trang_thai": dh["trang_thai"],
            }
            for dh in ds_don_hang[:SO_DONG_MAU_PREVIEW]
        ],
    }
    return ket_qua


def tao_danh_sach_tai_khoan_co_mat_khau(
    ds_tai_khoan_meta: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Sinh mật khẩu băm 1 lần cho nhóm Admin và Staff để chèn nhanh khi seed/import."""
    mat_khau_admin = bam_mat_khau("Admin@123")
    mat_khau_staff = bam_mat_khau("Staff@123")
    ket_qua: list[dict[str, Any]] = []
    for item in ds_tai_khoan_meta:
        ban_ghi = dict(item)
        ban_ghi["mat_khau_bam"] = (
            mat_khau_admin if item["vai_tro"] == "ADMIN" else mat_khau_staff
        )
        ket_qua.append(ban_ghi)
    return ket_qua


def chen_theo_lo_sql(db: Session, model: Any, ds_ban_ghi: list[dict[str, Any]]) -> None:
    """Chèn hàng loạt bản ghi theo từng lô kích thước cố định để tối ưu hiệu năng PostgreSQL."""
    for i in range(0, len(ds_ban_ghi), KICH_THUOC_LO_SQL):
        db.execute(insert(model), ds_ban_ghi[i : i + KICH_THUOC_LO_SQL])


class DichVuImportSuperstore(DichVuCoSo):
    """Dịch vụ Preview, Confirm và tra cứu lịch sử Import Dataset Superstore (Admin, PostgreSQL Local)."""

    def __init__(
        self,
        db: Session,
        tai_khoan: TaiKhoan | None = None,
        thu_muc_staging: Path | None = None,
    ) -> None:
        super().__init__(db)
        self._tai_khoan = tai_khoan
        self._dich_vu_kho = DichVuKho(db)
        self._thu_muc_staging = thu_muc_staging or _THU_MUC_STAGING_MAC_DINH

    def lay_danh_sach(
        self,
        trang_thai: TrangThaiLoImport | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[LoImportTomTatPhanHoi]:
        """Liệt kê lịch sử các lô Import Dataset Superstore mới nhất trước."""
        cau_lenh = select(LoImport).where(
            LoImport.loai_import == LoaiImportExcel.SUPERSTORE.value
        )
        if trang_thai is not None:
            cau_lenh = cau_lenh.where(LoImport.trang_thai == trang_thai.value)
        cau_lenh = (
            cau_lenh.order_by(LoImport.ngay_tao.desc(), LoImport.ma_lo.desc())
            .offset(bo_qua)
            .limit(gioi_han)
        )
        ket_qua: list[LoImportTomTatPhanHoi] = []
        for lo in self._db.scalars(cau_lenh):
            ket_qua.append(
                LoImportTomTatPhanHoi(
                    ma_lo=lo.ma_lo,
                    loai_import=LoaiImportExcel(lo.loai_import),
                    trang_thai=TrangThaiLoImport(lo.trang_thai),
                    ten_file=lo.ten_file,
                    ma_bam_file=lo.ma_bam_file,
                    ma_phien_preview=lo.ma_phien_preview,
                    ma_nv=lo.ma_nv,
                    ngay_tao=chuan_hoa_utc(lo.ngay_tao),
                    ngay_xac_nhan=chuan_hoa_utc(lo.ngay_xac_nhan)
                    if lo.ngay_xac_nhan is not None
                    else None,
                    tong_so_dong=lo.tong_so_dong,
                    so_dong_hop_le=lo.so_dong_hop_le,
                    so_dong_loi=lo.so_dong_loi,
                )
            )
        return ket_qua

    def lay_theo_ma(self, ma: str) -> LoImportChiTietPhanHoi:
        """Tra cứu chi tiết một lô Import Dataset Superstore theo mã lô."""
        lo = self._db.get(LoImport, ma)
        if lo is None or lo.loai_import != LoaiImportExcel.SUPERSTORE.value:
            raise KhongTimThayDuLieu(f"Không tìm thấy lô import Superstore '{ma}'.")

        ds_loi_raw = json.loads(lo.danh_sach_loi_json) if lo.danh_sach_loi_json else []
        ds_loi = [LoiSuperstore.model_validate(item) for item in ds_loi_raw]

        du_lieu_xem_truoc_raw = (
            json.loads(lo.du_lieu_xem_truoc_json) if lo.du_lieu_xem_truoc_json else []
        )
        if isinstance(du_lieu_xem_truoc_raw, dict):
            du_lieu_xem_truoc = [
                {k: v for k, v in du_lieu_xem_truoc_raw.items() if k != "staging_file"}
            ]
        else:
            du_lieu_xem_truoc = du_lieu_xem_truoc_raw

        ket_qua_raw = (
            json.loads(lo.ket_qua_thuc_thi_json) if lo.ket_qua_thuc_thi_json else []
        )
        ket_qua_thuc_thi = [ket_qua_raw] if isinstance(ket_qua_raw, dict) else ket_qua_raw

        ds_giao_dich = self._dich_vu_kho.lay_danh_sach(
            ma_lo=lo.ma_lo, sap_xep="asc", bo_qua=0, gioi_han=200
        )

        return LoImportChiTietPhanHoi(
            ma_lo=lo.ma_lo,
            loai_import=LoaiImportExcel(lo.loai_import),
            trang_thai=TrangThaiLoImport(lo.trang_thai),
            ten_file=lo.ten_file,
            ma_bam_file=lo.ma_bam_file,
            ma_phien_preview=lo.ma_phien_preview,
            ma_nv=lo.ma_nv,
            ngay_tao=chuan_hoa_utc(lo.ngay_tao),
            ngay_xac_nhan=chuan_hoa_utc(lo.ngay_xac_nhan)
            if lo.ngay_xac_nhan is not None
            else None,
            tong_so_dong=lo.tong_so_dong,
            so_dong_hop_le=lo.so_dong_hop_le,
            so_dong_loi=lo.so_dong_loi,
            du_lieu_xem_truoc=du_lieu_xem_truoc,
            danh_sach_loi=ds_loi,
            ket_qua_thuc_thi=ket_qua_thuc_thi,
            giao_dich_kho=ds_giao_dich,
        )

    def _kiem_tra_csdl_hop_le(self) -> None:
        """Đảm bảo chỉ cho phép Import Dataset Superstore trên PostgreSQL Local được cấu hình hợp lệ."""
        bind = self._db.get_bind()
        url_str = str(bind.url).lower()
        if "neon.tech" in url_str or "sslmode=require" in url_str:
            raise LoiNghiepVu(
                "Chức năng Import Dataset Superstore chỉ được phép chạy trên PostgreSQL Local, "
                "không cho phép thực hiện trên database Neon/remote.",
                ma_loi_http=403,
            )

        if bind.dialect.name == "postgresql":
            host = (bind.url.host or "").strip().lower()
            host_hop_le = host in ("", "localhost", "127.0.0.1", "::1") or host.startswith("/")
            if not host_hop_le:
                raise LoiNghiepVu(
                    f"Máy chủ PostgreSQL '{host}' không phải PostgreSQL Local. "
                    "Hệ thống chỉ cho phép Import Dataset Superstore trên PostgreSQL Local.",
                    ma_loi_http=403,
                )

            if settings.SUPERSTORE_DATABASE_NAME and settings.SUPERSTORE_DATABASE_NAME.strip():
                ten_db = self._db.execute(text("SELECT current_database()")).scalar_one()
                if ten_db != settings.SUPERSTORE_DATABASE_NAME.strip():
                    raise LoiNghiepVu(
                        f"Database đang kết nối ('{ten_db}') không khớp database đã cấu hình "
                        f"('{settings.SUPERSTORE_DATABASE_NAME}'). Hệ thống đã chặn để bảo vệ dữ liệu.",
                        ma_loi_http=403,
                    )

    def _kiem_tra_xung_dot_du_lieu_csdl(self) -> None:
        """Từ chối import nếu database đã có dữ liệu nghiệp vụ hoặc đã nhập Superstore trước đó."""
        da_xac_nhan = self._db.scalar(
            select(LoImport.ma_lo)
            .where(
                LoImport.loai_import == LoaiImportExcel.SUPERSTORE.value,
                LoImport.trang_thai == TrangThaiLoImport.CONFIRMED.value,
            )
            .limit(1)
        )
        if da_xac_nhan is not None:
            raise LoiNghiepVu(
                f"Dataset Superstore đã được nhập trước đó (lô '{da_xac_nhan}'). "
                "Hệ thống không cho phép nhập lại lên database đã có dữ liệu.",
                ma_loi_http=409,
                du_lieu_bo_sung={"da_import_superstore": True, "ma_lo_da_nhap": da_xac_nhan},
            )

        so_luong_bang: dict[str, int] = {
            "san_pham": int(self._db.scalar(select(func.count()).select_from(SanPham)) or 0),
            "khach_hang": int(self._db.scalar(select(func.count()).select_from(KhachHang)) or 0),
            "loai_sp": int(self._db.scalar(select(func.count()).select_from(LoaiSP)) or 0),
            "nha_cung_cap": int(self._db.scalar(select(func.count()).select_from(NhaCungCap)) or 0),
            "don_hang": int(self._db.scalar(select(func.count()).select_from(DonHang)) or 0),
            "ctdh": int(self._db.scalar(select(func.count()).select_from(ChiTietDonHang)) or 0),
            "lich_su_kho": int(self._db.scalar(select(func.count()).select_from(LichSuKho)) or 0),
        }
        so_nv_ngoai_admin = int(
            self._db.scalar(
                select(func.count()).select_from(NhanVien).where(NhanVien.ma_nv != "NV001")
            )
            or 0
        )
        so_tk_ngoai_admin = int(
            self._db.scalar(
                select(func.count()).select_from(TaiKhoan).where(TaiKhoan.ma_tk != "TK001")
            )
            or 0
        )
        if so_nv_ngoai_admin > 0:
            so_luong_bang["nhan_vien_bo_sung"] = so_nv_ngoai_admin
        if so_tk_ngoai_admin > 0:
            so_luong_bang["tai_khoan_bo_sung"] = so_tk_ngoai_admin

        bang_co_du_lieu = {k: v for k, v in so_luong_bang.items() if v > 0}
        if bang_co_du_lieu:
            chi_tiet = ", ".join(f"{ten}: {so:,}" for ten, so in bang_co_du_lieu.items())
            raise LoiNghiepVu(
                f"Database Superstore đã có dữ liệu nghiệp vụ ({chi_tiet}). "
                "Chỉ cho phép Import Dataset Superstore vào database Superstore trống dữ liệu nghiệp vụ.",
                ma_loi_http=409,
                du_lieu_bo_sung={"du_lieu_xung_dot": bang_co_du_lieu},
            )

    def _chuan_hoa_ma_lo(self, ma_lo_tuy_chon: str | None) -> str:
        if ma_lo_tuy_chon is not None and ma_lo_tuy_chon.strip():
            ma_lo = ma_lo_tuy_chon.strip()
            if not RE_MA_LO.match(ma_lo):
                raise LoiNghiepVu(
                    "Mã lô không hợp lệ (tối đa 40 ký tự, không chứa khoảng trắng hoặc '/').",
                    ma_loi_http=422,
                )
            return ma_lo
        thoi_diem = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"IMP-SS-{thoi_diem}-{uuid4().hex[:6].upper()}"

    def _khoa_lo_import(self, ma_lo: str) -> LoImport | None:
        cau_lenh = (
            select(LoImport)
            .where(LoImport.ma_lo == ma_lo)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._db.scalar(cau_lenh)

    def _duong_dan_staging(self, ten_file_staging: str) -> Path:
        return self._thu_muc_staging / Path(ten_file_staging).name

    def _luu_file_staging(self, ma_lo: str, ma_phien: str, noi_dung: bytes) -> str:
        """Ghi file staging riêng theo (ma_lo, ma_phien); tuyệt đối không xóa file phiên cũ trước khi commit."""
        self._thu_muc_staging.mkdir(parents=True, exist_ok=True)
        try:
            self._thu_muc_staging.chmod(0o700)
        except OSError:
            pass
        tien_to_sach = re.sub(r"[^A-Za-z0-9_-]", "_", ma_lo)
        ten_file_staging = f"{tien_to_sach}_{ma_phien}.xlsx"
        duong_dan = self._duong_dan_staging(ten_file_staging)
        duong_dan.write_bytes(noi_dung)
        try:
            duong_dan.chmod(0o600)
        except OSError:
            pass
        return ten_file_staging

    def _xoa_file_staging(self, ten_file_staging: str | None) -> None:
        if not ten_file_staging:
            return
        duong_dan = self._duong_dan_staging(ten_file_staging)
        try:
            if duong_dan.is_file():
                duong_dan.unlink()
        except OSError:
            pass

    def xem_truoc_file(
        self,
        ten_file: str,
        noi_dung: bytes,
        ma_lo_tuy_chon: str | None = None,
    ) -> XemTruocSuperstorePhanHoi:
        """Kiểm tra toàn bộ Dataset_Superstore.xlsx và trả thống kê xem trước (chưa ghi dữ liệu nghiệp vụ)."""
        assert self._tai_khoan is not None
        self._kiem_tra_csdl_hop_le()
        self._kiem_tra_xung_dot_du_lieu_csdl()

        ma_lo = self._chuan_hoa_ma_lo(ma_lo_tuy_chon)
        ma_bam_file = hashlib.sha256(noi_dung).hexdigest()

        lo_kiem_tra = self._db.get(LoImport, ma_lo)
        if lo_kiem_tra is not None and lo_kiem_tra.trang_thai == TrangThaiLoImport.CONFIRMED.value:
            raise TrungDuLieu(
                f"Mã lô '{ma_lo}' đã được xác nhận nhập trước đó, không thể dùng lại."
            )

        ket_qua = phan_tich_va_chuan_hoa_superstore(noi_dung=noi_dung, ten_file=ten_file)
        tong_ban_ghi = (
            ket_qua.thong_ke.nhan_vien
            + ket_qua.thong_ke.tai_khoan
            + ket_qua.thong_ke.khach_hang
            + ket_qua.thong_ke.loai_san_pham
            + ket_qua.thong_ke.nha_cung_cap
            + ket_qua.thong_ke.san_pham
            + ket_qua.thong_ke.don_hang
            + ket_qua.thong_ke.chi_tiet_don_hang
        )
        hop_le = ket_qua.hop_le
        trang_thai = TrangThaiLoImport.PREVIEW if hop_le else TrangThaiLoImport.INVALID
        ma_phien_preview = str(uuid4()) if hop_le else None
        ds_loi_json = [loi.model_dump(mode="json") for loi in ket_qua.danh_sach_loi]

        ten_file_staging: str | None = None
        if hop_le and ma_phien_preview is not None:
            ten_file_staging = self._luu_file_staging(ma_lo, ma_phien_preview, noi_dung)

        tom_tat_preview = {
            "thong_ke": ket_qua.thong_ke.model_dump(mode="json"),
            "danh_sach_canh_bao": ket_qua.danh_sach_canh_bao,
            "du_lieu_mau": ket_qua.du_lieu_mau,
            "staging_file": ten_file_staging,
        }

        ten_file_staging_cu: str | None = None
        try:
            lo_hien_co = self._khoa_lo_import(ma_lo)
            if lo_hien_co is not None and lo_hien_co.trang_thai == TrangThaiLoImport.CONFIRMED.value:
                self._db.rollback()
                self._xoa_file_staging(ten_file_staging)
                raise TrungDuLieu(
                    f"Mã lô '{ma_lo}' đã được xác nhận nhập trước đó, không thể ghi đè."
                )

            if lo_hien_co is not None and lo_hien_co.du_lieu_xem_truoc_json:
                try:
                    cu_json = json.loads(lo_hien_co.du_lieu_xem_truoc_json)
                    if isinstance(cu_json, dict):
                        ten_file_staging_cu = cu_json.get("staging_file")
                except (ValueError, TypeError):
                    ten_file_staging_cu = None

            if lo_hien_co is None:
                lo_hien_co = LoImport(
                    ma_lo=ma_lo,
                    loai_import=LoaiImportExcel.SUPERSTORE.value,
                    ten_file=ten_file[:255],
                    ma_bam_file=ma_bam_file,
                    ma_phien_preview=ma_phien_preview,
                    trang_thai=trang_thai.value,
                    ma_nv=self._tai_khoan.ma_nv,
                    tong_so_dong=tong_ban_ghi,
                    so_dong_hop_le=tong_ban_ghi if hop_le else 0,
                    so_dong_loi=ket_qua.tong_so_loi,
                    du_lieu_xem_truoc_json=json.dumps(tom_tat_preview, ensure_ascii=False),
                    danh_sach_loi_json=json.dumps(ds_loi_json, ensure_ascii=False),
                    ket_qua_thuc_thi_json=None,
                )
                self._db.add(lo_hien_co)
            else:
                lo_hien_co.loai_import = LoaiImportExcel.SUPERSTORE.value
                lo_hien_co.ten_file = ten_file[:255]
                lo_hien_co.ma_bam_file = ma_bam_file
                lo_hien_co.ma_phien_preview = ma_phien_preview
                lo_hien_co.trang_thai = trang_thai.value
                lo_hien_co.ma_nv = self._tai_khoan.ma_nv
                lo_hien_co.ngay_tao = datetime.now(timezone.utc)
                lo_hien_co.ngay_xac_nhan = None
                lo_hien_co.tong_so_dong = tong_ban_ghi
                lo_hien_co.so_dong_hop_le = tong_ban_ghi if hop_le else 0
                lo_hien_co.so_dong_loi = ket_qua.tong_so_loi
                lo_hien_co.du_lieu_xem_truoc_json = json.dumps(tom_tat_preview, ensure_ascii=False)
                lo_hien_co.danh_sach_loi_json = json.dumps(ds_loi_json, ensure_ascii=False)
                lo_hien_co.ket_qua_thuc_thi_json = None

            self._luu_thay_doi(lo_hien_co)
        except IntegrityError as loi:
            self._db.rollback()
            self._xoa_file_staging(ten_file_staging)
            raise TrungDuLieu(
                f"Mã lô '{ma_lo}' đang được xử lý đồng thời bởi yêu cầu khác, vui lòng thử lại."
            ) from loi
        except SQLAlchemyError:
            self._db.rollback()
            self._xoa_file_staging(ten_file_staging)
            raise

        # Chỉ dọn file staging của phiên cũ sau khi phiên mới đã commit thành công
        if ten_file_staging_cu and ten_file_staging_cu != ten_file_staging:
            self._xoa_file_staging(ten_file_staging_cu)

        if not hop_le:
            raise LoiNghiepVu(
                f"File Dataset Superstore có {ket_qua.tong_so_loi} lỗi kiểm tra. "
                "Chưa có dữ liệu nghiệp vụ nào bị thay đổi; vui lòng kiểm tra chi tiết lỗi bên dưới.",
                ma_loi_http=422,
                du_lieu_bo_sung={
                    "ma_lo": ma_lo,
                    "loai_import": LoaiImportExcel.SUPERSTORE.value,
                    "trang_thai": TrangThaiLoImport.INVALID.value,
                    "hop_le": False,
                    "co_the_xac_nhan": False,
                    "thong_ke": ket_qua.thong_ke.model_dump(mode="json"),
                    "tong_so_loi": ket_qua.tong_so_loi,
                    "tong_so_canh_bao": len(ket_qua.danh_sach_canh_bao),
                    "danh_sach_loi": ds_loi_json,
                    "danh_sach_canh_bao": ket_qua.danh_sach_canh_bao,
                },
            )

        assert ma_phien_preview is not None
        return XemTruocSuperstorePhanHoi(
            ma_lo=ma_lo,
            loai_import=LoaiImportExcel.SUPERSTORE,
            trang_thai=TrangThaiLoImport.PREVIEW,
            ten_file=lo_hien_co.ten_file,
            ma_bam_file=ma_bam_file,
            ma_phien_preview=ma_phien_preview,
            hop_le=True,
            co_the_xac_nhan=True,
            thong_ke=ket_qua.thong_ke,
            tong_so_loi=0,
            tong_so_canh_bao=len(ket_qua.danh_sach_canh_bao),
            danh_sach_loi=[],
            danh_sach_canh_bao=ket_qua.danh_sach_canh_bao,
            du_lieu_mau=ket_qua.du_lieu_mau,
            thong_bao=(
                "File Dataset Superstore hợp lệ và sẵn sàng nhập vào database Superstore. "
                f"Gọi POST /api/imports/superstore/{ma_lo}/confirm kèm ma_bam_file và ma_phien_preview để xác nhận."
            ),
        )

    def xac_nhan_lo(
        self,
        ma_lo: str,
        du_lieu: XacNhanImportYeuCau,
    ) -> KetQuaImportSuperstorePhanHoi:
        """Xác nhận nhập toàn bộ Dataset Superstore trong một transaction nguyên tử và khởi tạo tồn đầu."""
        assert self._tai_khoan is not None
        self._kiem_tra_csdl_hop_le()
        bat_dau = time.perf_counter()
        ten_file_staging: str | None = None

        try:
            # Khóa dòng nhân viên quản trị gốc NV001 để tuần tự hóa tuyệt đối các request Confirm đồng thời
            # kể cả khi hai request dùng hai mã lô khác nhau (không thêm bảng mới, không dùng khóa global Python).
            self._db.scalar(
                select(NhanVien)
                .where(NhanVien.ma_nv == "NV001")
                .with_for_update()
                .execution_options(populate_existing=True)
            )

            lo_import = self._khoa_lo_import(ma_lo)
            if lo_import is None:
                raise KhongTimThayDuLieu(f"Không tìm thấy lô import Superstore '{ma_lo}'.")
            if lo_import.loai_import != LoaiImportExcel.SUPERSTORE.value:
                raise LoiNghiepVu(
                    f"Lô '{ma_lo}' thuộc loại {lo_import.loai_import}, không phải lô Import Dataset Superstore.",
                    ma_loi_http=400,
                )
            if lo_import.trang_thai == TrangThaiLoImport.CONFIRMED.value:
                raise TrungDuLieu(
                    f"Lô import Superstore '{ma_lo}' đã được xác nhận trước đó, không thể nhập trùng."
                )
            if lo_import.trang_thai != TrangThaiLoImport.PREVIEW.value:
                raise LoiNghiepVu(
                    f"Lô import '{ma_lo}' đang ở trạng thái {lo_import.trang_thai}, không thể xác nhận.",
                    ma_loi_http=409,
                )
            if not lo_import.ma_phien_preview or lo_import.ma_phien_preview != du_lieu.ma_phien_preview:
                raise LoiNghiepVu(
                    "Mã phiên xem trước (ma_phien_preview) không khớp hoặc đã cũ. "
                    "Vui lòng thực hiện xem trước lại trước khi xác nhận.",
                    ma_loi_http=409,
                    du_lieu_bo_sung={"yeu_cau_preview_lai": True},
                )
            if lo_import.ma_bam_file != du_lieu.ma_bam_file:
                raise LoiNghiepVu(
                    "Mã băm file (ma_bam_file) không khớp với phiên xem trước hiện tại.",
                    ma_loi_http=409,
                )

            # Kiểm tra lại trạng thái database tại thời điểm xác nhận
            self._kiem_tra_xung_dot_du_lieu_csdl()

            thong_tin_preview = (
                json.loads(lo_import.du_lieu_xem_truoc_json)
                if lo_import.du_lieu_xem_truoc_json
                else {}
            )
            ten_file_staging = (
                thong_tin_preview.get("staging_file")
                if isinstance(thong_tin_preview, dict)
                else None
            )
            if not ten_file_staging:
                raise LoiNghiepVu(
                    "Không tìm thấy dữ liệu tạm của phiên xem trước. Vui lòng tải lại file và xem trước lại.",
                    ma_loi_http=409,
                )

            duong_dan_staging = self._duong_dan_staging(ten_file_staging)
            if not duong_dan_staging.is_file():
                raise LoiNghiepVu(
                    "File tạm của phiên xem trước đã hết hạn hoặc bị xóa. Vui lòng xem trước lại.",
                    ma_loi_http=409,
                )

            noi_dung = duong_dan_staging.read_bytes()
            if hashlib.sha256(noi_dung).hexdigest() != lo_import.ma_bam_file:
                raise LoiNghiepVu(
                    "Tính toàn vẹn file xem trước đã bị thay đổi (SHA-256 không khớp). Vui lòng tải lại file.",
                    ma_loi_http=409,
                )

            ket_qua = phan_tich_va_chuan_hoa_superstore(
                noi_dung=noi_dung, ten_file=lo_import.ten_file
            )
            if not ket_qua.hop_le:
                raise LoiNghiepVu(
                    f"Dữ liệu file Superstore không hợp lệ ({ket_qua.tong_so_loi} lỗi), không thể xác nhận.",
                    ma_loi_http=422,
                )

            # 1. Nhân viên: cập nhật NV001 khởi tạo tối thiểu (giữ nguyên khóa ngoại TK001) và chèn NV002..NV013
            ds_nv_chen_moi: list[dict[str, Any]] = []
            for nv_data in ket_qua.ds_nhan_vien:
                nv_hien_co = self._db.get(NhanVien, nv_data["ma_nv"])
                if nv_hien_co is not None:
                    nv_hien_co.ho_ten = nv_data["ho_ten"]
                    nv_hien_co.email = nv_data["email"]
                    nv_hien_co.sdt = nv_data["sdt"]
                    nv_hien_co.chuc_vu = nv_data["chuc_vu"]
                    nv_hien_co.luong_cb = nv_data["luong_cb"]
                    nv_hien_co.dang_lam_viec = nv_data["dang_lam_viec"]
                else:
                    ds_nv_chen_moi.append(nv_data)
            if ds_nv_chen_moi:
                chen_theo_lo_sql(self._db, NhanVien, ds_nv_chen_moi)
            self._db.flush()

            # 2. Tài khoản: giữ nguyên TK001 đang đăng nhập và chèn các tài khoản Staff (TK002..TK012)
            ds_tk_day_du = tao_danh_sach_tai_khoan_co_mat_khau(ket_qua.ds_tai_khoan_meta)
            ds_tk_chen_moi = [
                tk for tk in ds_tk_day_du if self._db.get(TaiKhoan, tk["ma_tk"]) is None
            ]
            if ds_tk_chen_moi:
                chen_theo_lo_sql(self._db, TaiKhoan, ds_tk_chen_moi)

            # 3. Các bảng danh mục, sản phẩm, đơn hàng, chi tiết đơn hàng
            chen_theo_lo_sql(self._db, KhachHang, ket_qua.ds_khach_hang)
            chen_theo_lo_sql(self._db, LoaiSP, ket_qua.ds_loai_sp)
            chen_theo_lo_sql(self._db, NhaCungCap, ket_qua.ds_nha_cung_cap)
            chen_theo_lo_sql(self._db, SanPham, ket_qua.ds_san_pham)
            chen_theo_lo_sql(self._db, DonHang, ket_qua.ds_don_hang)
            chen_theo_lo_sql(self._db, ChiTietDonHang, ket_qua.ds_ctdh)

            # 4. Khởi tạo tồn đầu (TON_DAU, nguon_ton_dau='HE_THONG') cho 100% sản phẩm; không tạo BAN_HANG lịch sử
            thoi_diem = datetime.now(timezone.utc)
            ds_ton_dau = [
                {
                    "ma_sp": sp["ma_sp"],
                    "thoi_gian": thoi_diem,
                    "ma_nv": self._tai_khoan.ma_nv,
                    "loai_giao_dich": LoaiGiaoDichKho.TON_DAU.value,
                    "nguon_ton_dau": NguonTonDau.HE_THONG.value,
                    "so_luong_thay_doi": sp["ton_kho"],
                    "ton_truoc": 0,
                    "ton_sau": sp["ton_kho"],
                    "ma_dh": None,
                    "ma_lo": ma_lo,
                    "ghi_chu": f"Khởi tạo tồn đầu từ Import Dataset Superstore (lô {ma_lo})",
                }
                for sp in ket_qua.ds_san_pham
            ]
            chen_theo_lo_sql(self._db, LichSuKho, ds_ton_dau)

            # 5. Đánh dấu lô CONFIRMED trong cùng transaction
            thoi_gian_giay = round(time.perf_counter() - bat_dau, 3)
            lo_import.trang_thai = TrangThaiLoImport.CONFIRMED.value
            lo_import.ngay_xac_nhan = thoi_diem
            lo_import.ket_qua_thuc_thi_json = json.dumps(
                {
                    "thong_ke": ket_qua.thong_ke.model_dump(mode="json"),
                    "thoi_gian_xu_ly_giay": thoi_gian_giay,
                },
                ensure_ascii=False,
            )
            self._luu_thay_doi(lo_import)
        except IntegrityError as loi:
            self._db.rollback()
            raise LoiNghiepVu(
                "Xung đột dữ liệu trong quá trình nhập Dataset Superstore; toàn bộ giao dịch đã được hoàn tác.",
                ma_loi_http=409,
            ) from loi
        except (LoiNghiepVu, SQLAlchemyError):
            self._db.rollback()
            raise

        # Chỉ xóa file tạm sau khi commit thành công
        self._xoa_file_staging(ten_file_staging)

        return KetQuaImportSuperstorePhanHoi(
            ma_lo=lo_import.ma_lo,
            loai_import=LoaiImportExcel.SUPERSTORE,
            trang_thai=TrangThaiLoImport.CONFIRMED,
            ten_file=lo_import.ten_file,
            ma_bam_file=lo_import.ma_bam_file,
            ma_phien_preview=lo_import.ma_phien_preview or du_lieu.ma_phien_preview,
            ngay_xac_nhan=chuan_hoa_utc(lo_import.ngay_xac_nhan)
            if lo_import.ngay_xac_nhan is not None
            else None,
            thoi_gian_xu_ly_giay=thoi_gian_giay,
            thong_ke=ket_qua.thong_ke,
            thong_bao=(
                f"Nhập trọn vẹn Dataset Superstore thành công: "
                f"{ket_qua.thong_ke.san_pham:,} sản phẩm, "
                f"{ket_qua.thong_ke.khach_hang:,} khách hàng, "
                f"{ket_qua.thong_ke.don_hang:,} đơn hàng và "
                f"{ket_qua.thong_ke.ton_dau:,} bản ghi tồn đầu."
            ),
        )
