"""Lớp dịch vụ và bộ xử lý OOP nhập dữ liệu sản phẩm và nhập kho theo lô từ Excel."""

from __future__ import annotations

import hashlib
import io
import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, override
from uuid import uuid4
from zipfile import BadZipFile

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.lich_su_kho import LoaiGiaoDichKho, NguonTonDau
from app.models.lo_import import LoImport, LoaiImportExcel, TrangThaiLoImport
from app.models.loai_sp import LoaiSP
from app.models.nha_cung_cap import NhaCungCap
from app.models.san_pham import SanPham
from app.models.tai_khoan import TaiKhoan
from app.schemas.import_excel import (
    LoImportChiTietPhanHoi,
    LoImportTomTatPhanHoi,
    LoiDongExcel,
    XacNhanImportYeuCau,
    XemTruocImportPhanHoi,
    chuan_hoa_gia_tri_loi_json,
)
from app.schemas.san_pham import TON_KHO_TOI_DA
from app.services.base import DichVuCoSo
from app.services.kho import DichVuKho, chuan_hoa_utc

# Giới hạn an toàn cho file Excel tải lên
KICH_THUOC_FILE_TOI_DA_BYTES = 5 * 1024 * 1024  # 5 MB
SO_DONG_TOI_DA = 2_000
GIA_BAN_TOI_DA = 9_999_999_999_999_999

RE_MA_DINH_DANH = re.compile(r"^[^/\s]{1,20}$")
RE_MA_LO = re.compile(r"^[^/\s]{1,40}$")

# Ánh xạ linh hoạt tiêu đề cột chuẩn (hoặc tiếng Việt có dấu) về tên trường nội bộ
ANH_XA_TEN_COT: dict[str, str] = {
    "ma_sp": "ma_sp",
    "mã sp": "ma_sp",
    "mã sản phẩm": "ma_sp",
    "ten_sp": "ten_sp",
    "tên sp": "ten_sp",
    "tên sản phẩm": "ten_sp",
    "ma_loai_sp": "ma_loai_sp",
    "mã loại": "ma_loai_sp",
    "mã loại sp": "ma_loai_sp",
    "mã loại sản phẩm": "ma_loai_sp",
    "ma_ncc": "ma_ncc",
    "mã ncc": "ma_ncc",
    "mã nhà cung cấp": "ma_ncc",
    "don_gia": "don_gia",
    "đơn giá": "don_gia",
    "đơn giá vnđ": "don_gia",
    "đơn giá (vnđ)": "don_gia",
    "ton_dau": "ton_dau",
    "tồn đầu": "ton_dau",
    "so_luong_nhap": "so_luong_nhap",
    "số lượng nhập": "so_luong_nhap",
    "ghi_chu": "ghi_chu",
    "ghi chú": "ghi_chu",
}


def _chuan_hoa_chuoi(gia_tri: Any) -> str:
    """Chuyển giá trị ô Excel thành chuỗi đã cắt khoảng trắng hai đầu."""
    if gia_tri is None:
        return ""
    return str(gia_tri).strip()


def _o_co_du_lieu(gia_tri: Any) -> bool:
    """Kiểm tra một ô Excel có thực sự chứa dữ liệu hay không (0 và False vẫn là có dữ liệu)."""
    if gia_tri is None:
        return False
    if isinstance(gia_tri, str):
        return gia_tri.strip() != ""
    return True


def _doc_so_nguyen(gia_tri: Any) -> tuple[int | None, str | None]:
    """Đọc số nguyên nghiêm ngặt từ ô Excel; từ chối boolean, số thập phân lẻ và chữ."""
    if gia_tri is None or (isinstance(gia_tri, str) and gia_tri.strip() == ""):
        return None, "Giá trị không được để trống."
    if isinstance(gia_tri, bool):
        return None, "Giá trị phải là số nguyên, không được là kiểu đúng/sai (boolean)."
    if isinstance(gia_tri, int):
        return gia_tri, None
    if isinstance(gia_tri, float):
        if gia_tri != gia_tri or gia_tri in (float("inf"), float("-inf")):
            return None, "Giá trị số không hợp lệ."
        if not gia_tri.is_integer():
            return None, "Giá trị phải là số nguyên, không được có phần thập phân."
        return int(gia_tri), None
    if isinstance(gia_tri, str):
        chuoi = gia_tri.strip()
        if re.fullmatch(r"[+-]?\d+", chuoi):
            return int(chuoi), None
        return None, "Giá trị phải là số nguyên hợp lệ."
    return None, "Kiểu dữ liệu không hợp lệ, yêu cầu số nguyên."


def _dinh_dang_header_template(ws: Any, ds_cot: list[tuple[str, int]]) -> None:
    """Trang trí dòng tiêu đề và độ rộng cột cho file Excel mẫu."""
    fill_header = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    border_thin = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )
    for idx, (ten_cot, do_rong) in enumerate(ds_cot, start=1):
        cell = ws.cell(row=1, column=idx, value=ten_cot)
        cell.fill = fill_header
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border_thin
        col_letter = openpyxl.utils.get_column_letter(idx)
        ws.column_dimensions[col_letter].width = do_rong
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


class BoXuLyExcelCoSo(ABC):
    """Lớp trừu tượng dùng chung phần đọc/kiểm tra file Excel; lớp con định nghĩa nghiệp vụ."""

    loai_import: LoaiImportExcel
    cot_bat_buoc: tuple[str, ...]
    cot_hop_le: tuple[str, ...]

    def __init__(self, db: Session) -> None:
        self._db = db
        self._dich_vu_kho = DichVuKho(db)

    def doc_va_chuan_hoa_file(
        self,
        ten_file: str,
        noi_dung: bytes,
    ) -> list[tuple[int, dict[str, Any]]]:
        """Kiểm tra định dạng .xlsx, dung lượng, số dòng, cấu trúc cột và trả danh sách dòng."""
        if not ten_file or not ten_file.lower().endswith(".xlsx"):
            raise LoiNghiepVu(
                "Định dạng file không hợp lệ. Chỉ chấp nhận file Excel có đuôi .xlsx.",
                ma_loi_http=400,
            )
        if not noi_dung:
            raise LoiNghiepVu("File tải lên đang rỗng.", ma_loi_http=400)
        if len(noi_dung) > KICH_THUOC_FILE_TOI_DA_BYTES:
            raise LoiNghiepVu(
                f"Dung lượng file vượt quá giới hạn cho phép ({KICH_THUOC_FILE_TOI_DA_BYTES // (1024 * 1024)} MB).",
                ma_loi_http=400,
            )

        # Kiểm tra cấu trúc cột, ô ngoài header và công thức Excel ở chế độ data_only=False
        # để không bỏ sót ô công thức chưa có cached value (vì data_only=True sẽ đọc ra None).
        try:
            wb_cau_truc = openpyxl.load_workbook(
                io.BytesIO(noi_dung), read_only=True, data_only=False
            )
        except (BadZipFile, InvalidFileException, OSError, KeyError, ValueError) as loi:
            raise LoiNghiepVu(
                "Không thể đọc file Excel. File có thể bị hỏng hoặc không đúng chuẩn .xlsx.",
                ma_loi_http=400,
            ) from loi

        loi_cot_khong_tieu_de: list[dict[str, Any]] = []
        cot_theo_vi_tri: list[str] = []
        try:
            if not wb_cau_truc.worksheets:
                raise LoiNghiepVu("File Excel không có trang tính (sheet) nào.", ma_loi_http=400)
            ws_ct = wb_cau_truc.worksheets[0]
            iter_dong_cell = ws_ct.iter_rows(values_only=False)
            dong_tieu_de_cell = next(iter_dong_cell, None)
            if dong_tieu_de_cell is None:
                raise LoiNghiepVu("File Excel không có dòng tiêu đề cột.", ma_loi_http=422)

            # Cắt các ô trống liên tiếp ở cuối dòng tiêu đề
            tieu_de_raw = [cell.value for cell in dong_tieu_de_cell]
            while tieu_de_raw and (
                tieu_de_raw[-1] is None or str(tieu_de_raw[-1]).strip() == ""
            ):
                tieu_de_raw.pop()

            if not tieu_de_raw:
                raise LoiNghiepVu("Dòng tiêu đề của file Excel bị trống.", ma_loi_http=422)

            da_thay_cot: set[str] = set()
            cot_khong_hop_le: list[str] = []

            for gia_tri_cot in tieu_de_raw:
                goc = _chuan_hoa_chuoi(gia_tri_cot)
                chuan = ANH_XA_TEN_COT.get(goc.lower())
                if not goc or chuan is None or chuan not in self.cot_hop_le:
                    cot_khong_hop_le.append(goc or "(cột trống)")
                    continue
                if chuan in da_thay_cot:
                    raise LoiNghiepVu(
                        f"Cấu trúc file không hợp lệ: cột '{chuan}' bị lặp lại nhiều lần.",
                        ma_loi_http=422,
                    )
                da_thay_cot.add(chuan)
                cot_theo_vi_tri.append(chuan)

            if cot_khong_hop_le:
                raise LoiNghiepVu(
                    "Cấu trúc cột không khớp với mẫu yêu cầu. "
                    f"Cột không hợp lệ: {', '.join(cot_khong_hop_le)}. "
                    f"Các cột hợp lệ: {', '.join(self.cot_hop_le)}.",
                    ma_loi_http=422,
                )

            cot_thieu = [c for c in self.cot_bat_buoc if c not in da_thay_cot]
            if cot_thieu:
                raise LoiNghiepVu(
                    f"Thiếu cột bắt buộc trong file Excel: {', '.join(cot_thieu)}.",
                    ma_loi_http=422,
                )

            so_cot_doc = len(cot_theo_vi_tri)
            for so_dong, dong_cell in enumerate(iter_dong_cell, start=2):
                for chi_so_cot in range(so_cot_doc, len(dong_cell)):
                    o_excel = dong_cell[chi_so_cot]
                    gia_tri_ngoai = o_excel.value
                    la_cong_thuc = getattr(o_excel, "data_type", None) == "f" or (
                        isinstance(gia_tri_ngoai, str) and gia_tri_ngoai.startswith("=")
                    )
                    if la_cong_thuc or _o_co_du_lieu(gia_tri_ngoai):
                        ten_cot_excel = openpyxl.utils.get_column_letter(chi_so_cot + 1)
                        toa_do = f"{ten_cot_excel}{so_dong}"
                        nguyen_nhan = (
                            f"Ô {toa_do} nằm ở cột không có tiêu đề nhưng chứa công thức Excel. "
                            "Vui lòng xóa công thức thừa hoặc đặt đúng cột theo mẫu."
                            if la_cong_thuc
                            else f"Ô {toa_do} nằm ở cột không có tiêu đề nhưng chứa dữ liệu. "
                            "Vui lòng xóa dữ liệu thừa hoặc đặt đúng cột theo mẫu."
                        )
                        loi_cot_khong_tieu_de.append(
                            LoiDongExcel(
                                dong=so_dong,
                                cot=toa_do,
                                gia_tri=chuan_hoa_gia_tri_loi_json(gia_tri_ngoai),
                                nguyen_nhan=nguyen_nhan,
                            ).model_dump(mode="json")
                        )
        finally:
            wb_cau_truc.close()

        if loi_cot_khong_tieu_de:
            ds_toa_do = ", ".join(item["cot"] for item in loi_cot_khong_tieu_de[:10])
            raise LoiNghiepVu(
                f"Phát hiện dữ liệu hoặc công thức nằm ở cột không có tiêu đề tại: {ds_toa_do}. "
                "Hệ thống từ chối bỏ qua nội dung ngoài cấu trúc cột mẫu.",
                ma_loi_http=422,
                du_lieu_bo_sung={"danh_sach_loi": loi_cot_khong_tieu_de},
            )

        # Đọc giá trị thực tế trong phạm vi các cột hợp lệ ở chế độ data_only=True
        wb = openpyxl.load_workbook(
            io.BytesIO(noi_dung), read_only=True, data_only=True
        )
        try:
            ws = wb.worksheets[0]
            iter_dong = ws.iter_rows(values_only=True)
            next(iter_dong, None)  # Bỏ dòng tiêu đề đã kiểm tra ở lượt 1

            ket_qua: list[tuple[int, dict[str, Any]]] = []
            so_cot_doc = len(cot_theo_vi_tri)
            for so_dong, dong in enumerate(iter_dong, start=2):
                gia_tri_dong = list(dong[:so_cot_doc])
                while len(gia_tri_dong) < so_cot_doc:
                    gia_tri_dong.append(None)
                if not any(_o_co_du_lieu(v) for v in gia_tri_dong):
                    continue
                ket_qua.append((so_dong, dict(zip(cot_theo_vi_tri, gia_tri_dong))))
                if len(ket_qua) > SO_DONG_TOI_DA:
                    raise LoiNghiepVu(
                        f"Số dòng dữ liệu vượt quá giới hạn tối đa ({SO_DONG_TOI_DA} dòng/lô).",
                        ma_loi_http=400,
                    )

            if not ket_qua:
                raise LoiNghiepVu(
                    "File Excel không chứa dòng dữ liệu nào để nhập.",
                    ma_loi_http=422,
                )
            return ket_qua
        finally:
            wb.close()

    @abstractmethod
    def tao_file_mau(self) -> bytes:
        """Tạo file Excel mẫu .xlsx gồm sheet dữ liệu và sheet hướng dẫn."""

    @abstractmethod
    def kiem_tra_du_lieu(
        self, cac_dong: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[LoiDongExcel]]:
        """Kiểm tra toàn bộ quy tắc nghiệp vụ từng dòng; trả về (dòng hợp lệ, danh sách lỗi)."""

    @abstractmethod
    def thuc_thi_xac_nhan(
        self,
        lo_import: LoImport,
        du_lieu_xem_truoc: list[dict[str, Any]],
        ma_nv: str,
    ) -> list[dict[str, Any]]:
        """Kiểm tra lại dữ liệu hiện tại và lưu toàn bộ lô trong transaction đang mở."""


class BoXuLyImportSanPham(BoXuLyExcelCoSo):
    """Xử lý mẫu A: Import tạo mới danh sách sản phẩm kèm tồn đầu."""

    loai_import = LoaiImportExcel.TAO_SAN_PHAM
    cot_bat_buoc = ("ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau")
    cot_hop_le = ("ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau")

    @override
    def tao_file_mau(self) -> bytes:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "SanPhamMoi"
        _dinh_dang_header_template(
            ws,
            [
                ("ma_sp", 22),
                ("ten_sp", 36),
                ("ma_loai_sp", 16),
                ("ma_ncc", 16),
                ("don_gia", 18),
                ("ton_dau", 14),
            ],
        )
        # 2 dòng ví dụ mẫu để người dùng biết định dạng
        ws.append(["SP-MOI-001", "Bàn làm việc gỗ sồi 1m2", "LSP01", "NCC001", 2500000, 10])
        ws.append(["SP-MOI-002", "Chuột không dây công thái học", "LSP02", "NCC003", 450000, 0])
        for row_idx in (2, 3):
            ws.cell(row=row_idx, column=5).number_format = "#,##0"
            ws.cell(row=row_idx, column=6).number_format = "#,##0"

        ws_hd = wb.create_sheet("HuongDan")
        ws_hd.append(["Cột", "Bắt buộc", "Quy tắc nhập dữ liệu"])
        ws_hd.append(["ma_sp", "Có", "Mã sản phẩm mới, 1-20 ký tự, không khoảng trắng/dấu '/', chưa tồn tại trong CSDL và không trùng trong file."])
        ws_hd.append(["ten_sp", "Có", "Tên sản phẩm, tối đa 255 ký tự."])
        ws_hd.append(["ma_loai_sp", "Có", "Mã loại sản phẩm đã tồn tại trong bảng loai_sp."])
        ws_hd.append(["ma_ncc", "Có", "Mã nhà cung cấp đã tồn tại trong bảng nha_cung_cap."])
        ws_hd.append(["don_gia", "Có", "Đơn giá VNĐ, số nguyên dương (> 0)."])
        ws_hd.append(["ton_dau", "Có", "Tồn kho ban đầu, số nguyên không âm (>= 0). Sẽ ghi nhận vào nhật ký kho với loại TON_DAU."])
        _dinh_dang_header_template(ws_hd, [("Cột", 18), ("Bắt buộc", 12), ("Quy tắc nhập dữ liệu", 90)])

        bo_dem = io.BytesIO()
        wb.save(bo_dem)
        return bo_dem.getvalue()

    @override
    def kiem_tra_du_lieu(
        self, cac_dong: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[LoiDongExcel]]:
        ds_loai_hop_le = set(self._db.scalars(select(LoaiSP.ma_loai_sp)))
        ds_ncc_hop_le = set(self._db.scalars(select(NhaCungCap.ma_ncc)))
        ds_ma_sp_file = {
            _chuan_hoa_chuoi(dong.get("ma_sp"))
            for _, dong in cac_dong
            if _chuan_hoa_chuoi(dong.get("ma_sp"))
        }
        ds_ma_sp_ton_tai = (
            set(
                self._db.scalars(
                    select(SanPham.ma_sp).where(SanPham.ma_sp.in_(ds_ma_sp_file))
                )
            )
            if ds_ma_sp_file
            else set()
        )

        da_xuat_hien: dict[str, int] = {}
        du_lieu_hop_le: list[dict[str, Any]] = []
        ds_loi: list[LoiDongExcel] = []

        for so_dong, dong in cac_dong:
            loi_dong_nay: list[LoiDongExcel] = []

            ma_sp = _chuan_hoa_chuoi(dong.get("ma_sp"))
            ten_sp = " ".join(_chuan_hoa_chuoi(dong.get("ten_sp")).split())
            ma_loai_sp = _chuan_hoa_chuoi(dong.get("ma_loai_sp"))
            ma_ncc = _chuan_hoa_chuoi(dong.get("ma_ncc"))
            don_gia_raw = dong.get("don_gia")
            ton_dau_raw = dong.get("ton_dau")

            if not ma_sp:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_sp", gia_tri=dong.get("ma_sp"),
                        nguyen_nhan="Mã sản phẩm không được để trống.",
                    )
                )
            elif not RE_MA_DINH_DANH.fullmatch(ma_sp):
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_sp", gia_tri=ma_sp,
                        nguyen_nhan="Mã sản phẩm phải từ 1 đến 20 ký tự, không chứa khoảng trắng hoặc dấu '/'.",
                    )
                )
            else:
                if ma_sp in da_xuat_hien:
                    loi_dong_nay.append(
                        LoiDongExcel(
                            dong=so_dong, cot="ma_sp", gia_tri=ma_sp,
                            nguyen_nhan=f"Mã sản phẩm bị trùng với dòng {da_xuat_hien[ma_sp]} trong cùng file.",
                        )
                    )
                else:
                    da_xuat_hien[ma_sp] = so_dong
                if ma_sp in ds_ma_sp_ton_tai:
                    loi_dong_nay.append(
                        LoiDongExcel(
                            dong=so_dong, cot="ma_sp", gia_tri=ma_sp,
                            nguyen_nhan="Mã sản phẩm đã tồn tại trong cơ sở dữ liệu. Hãy dùng mẫu nhập thêm hàng nếu muốn cộng tồn.",
                        )
                    )

            if not ten_sp:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ten_sp", gia_tri=dong.get("ten_sp"),
                        nguyen_nhan="Tên sản phẩm không được để trống.",
                    )
                )
            elif len(ten_sp) > 255:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ten_sp", gia_tri=ten_sp[:40] + "...",
                        nguyen_nhan="Tên sản phẩm vượt quá độ dài tối đa 255 ký tự.",
                    )
                )

            if not ma_loai_sp:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_loai_sp", gia_tri=dong.get("ma_loai_sp"),
                        nguyen_nhan="Mã loại sản phẩm không được để trống.",
                    )
                )
            elif ma_loai_sp not in ds_loai_hop_le:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_loai_sp", gia_tri=ma_loai_sp,
                        nguyen_nhan=f"Mã loại sản phẩm '{ma_loai_sp}' không tồn tại trong hệ thống.",
                    )
                )

            if not ma_ncc:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_ncc", gia_tri=dong.get("ma_ncc"),
                        nguyen_nhan="Mã nhà cung cấp không được để trống.",
                    )
                )
            elif ma_ncc not in ds_ncc_hop_le:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_ncc", gia_tri=ma_ncc,
                        nguyen_nhan=f"Mã nhà cung cấp '{ma_ncc}' không tồn tại trong hệ thống.",
                    )
                )

            don_gia, loi_gia = _doc_so_nguyen(don_gia_raw)
            if loi_gia is not None:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="don_gia", gia_tri=don_gia_raw,
                        nguyen_nhan=f"Đơn giá không hợp lệ: {loi_gia}",
                    )
                )
            elif don_gia is not None and (don_gia <= 0 or don_gia > GIA_BAN_TOI_DA):
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="don_gia", gia_tri=don_gia,
                        nguyen_nhan="Đơn giá VNĐ phải là số nguyên dương lớn hơn 0.",
                    )
                )

            ton_dau, loi_ton = _doc_so_nguyen(ton_dau_raw)
            if loi_ton is not None:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ton_dau", gia_tri=ton_dau_raw,
                        nguyen_nhan=f"Tồn đầu không hợp lệ: {loi_ton}",
                    )
                )
            elif ton_dau is not None and (ton_dau < 0 or ton_dau > TON_KHO_TOI_DA):
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ton_dau", gia_tri=ton_dau,
                        nguyen_nhan="Tồn đầu phải là số nguyên không âm (>= 0).",
                    )
                )

            if loi_dong_nay:
                ds_loi.extend(loi_dong_nay)
            else:
                du_lieu_hop_le.append(
                    {
                        "dong": so_dong,
                        "ma_sp": ma_sp,
                        "ten_sp": ten_sp,
                        "ma_loai_sp": ma_loai_sp,
                        "ma_ncc": ma_ncc,
                        "don_gia": don_gia,
                        "ton_dau": ton_dau,
                    }
                )

        return du_lieu_hop_le, ds_loi

    @override
    def thuc_thi_xac_nhan(
        self,
        lo_import: LoImport,
        du_lieu_xem_truoc: list[dict[str, Any]],
        ma_nv: str,
    ) -> list[dict[str, Any]]:
        """Kiểm tra lại mã SP và khóa ngoại tại thời điểm xác nhận, tạo SP và ghi TON_DAU."""
        ds_ma_sp = [d["ma_sp"] for d in du_lieu_xem_truoc]
        da_ton_tai = sorted(
            self._db.scalars(select(SanPham.ma_sp).where(SanPham.ma_sp.in_(ds_ma_sp)))
        )
        if da_ton_tai:
            raise LoiNghiepVu(
                "Dữ liệu đã thay đổi sau khi xem trước: một số mã sản phẩm đã tồn tại trong CSDL. "
                "Vui lòng xem trước lại.",
                ma_loi_http=409,
                du_lieu_bo_sung={
                    "yeu_cau_preview_lai": True,
                    "san_pham_da_ton_tai": da_ton_tai,
                },
            )

        ds_loai_hop_le = set(self._db.scalars(select(LoaiSP.ma_loai_sp)))
        ds_ncc_hop_le = set(self._db.scalars(select(NhaCungCap.ma_ncc)))

        ket_qua: list[dict[str, Any]] = []
        for dong in du_lieu_xem_truoc:
            if dong["ma_loai_sp"] not in ds_loai_hop_le:
                raise LoiNghiepVu(
                    f"Loại sản phẩm '{dong['ma_loai_sp']}' không còn tồn tại. Vui lòng xem trước lại.",
                    ma_loi_http=409,
                    du_lieu_bo_sung={"yeu_cau_preview_lai": True},
                )
            if dong["ma_ncc"] not in ds_ncc_hop_le:
                raise LoiNghiepVu(
                    f"Nhà cung cấp '{dong['ma_ncc']}' không còn tồn tại. Vui lòng xem trước lại.",
                    ma_loi_http=409,
                    du_lieu_bo_sung={"yeu_cau_preview_lai": True},
                )

            san_pham_moi = SanPham(
                ma_sp=dong["ma_sp"],
                ten_sp=dong["ten_sp"],
                ma_loai_sp=dong["ma_loai_sp"],
                ma_ncc=dong["ma_ncc"],
                don_gia=Decimal(str(dong["don_gia"])),
                ton_kho=dong["ton_dau"],
                dang_kinh_doanh=True,
            )
            self._db.add(san_pham_moi)
            self._db.flush()
            self._dich_vu_kho.ghi_nhan_ton_dau_cho_san_pham(
                san_pham=san_pham_moi,
                ma_nv=ma_nv,
                ma_lo=lo_import.ma_lo,
                ghi_chu=f"Tạo sản phẩm mới từ Excel (lô {lo_import.ma_lo})",
                nguon_ton_dau=NguonTonDau.TAO_MOI_SP,
            )
            ket_qua.append(
                {
                    "dong": dong["dong"],
                    "ma_sp": san_pham_moi.ma_sp,
                    "ten_sp": san_pham_moi.ten_sp,
                    "don_gia": dong["don_gia"],
                    "ton_truoc": 0,
                    "so_luong_thay_doi": san_pham_moi.ton_kho,
                    "ton_sau": san_pham_moi.ton_kho,
                }
            )
        return ket_qua


class BoXuLyImportNhapKho(BoXuLyExcelCoSo):
    """Xử lý mẫu B: Import nhập thêm hàng cho các sản phẩm đã tồn tại."""

    loai_import = LoaiImportExcel.NHAP_THEM_HANG
    cot_bat_buoc = ("ma_sp", "so_luong_nhap")
    cot_hop_le = ("ma_sp", "so_luong_nhap", "ghi_chu")

    @override
    def tao_file_mau(self) -> bytes:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "NhapThemHang"
        _dinh_dang_header_template(
            ws,
            [
                ("ma_sp", 24),
                ("so_luong_nhap", 18),
                ("ghi_chu", 40),
            ],
        )
        ws.append(["OFF-BI-10003350", 20, "Nhập bổ sung lô hàng đợt 1"])
        ws.append(["TEC-AC-10003063", 5, "Nhập bổ sung thiết bị công nghệ"])
        for row_idx in (2, 3):
            ws.cell(row=row_idx, column=2).number_format = "#,##0"

        ws_hd = wb.create_sheet("HuongDan")
        ws_hd.append(["Cột", "Bắt buộc", "Quy tắc nhập dữ liệu"])
        ws_hd.append(["ma_sp", "Có", "Mã sản phẩm đã tồn tại trong CSDL, không được trùng lặp trong cùng file."])
        ws_hd.append(["so_luong_nhap", "Có", "Số lượng nhập thêm, phải là số nguyên dương (> 0). Hệ thống sẽ cộng vào tồn kho hiện tại."])
        ws_hd.append(["ghi_chu", "Không", "Ghi chú cho giao dịch nhập kho (tối đa 255 ký tự)."])
        _dinh_dang_header_template(ws_hd, [("Cột", 18), ("Bắt buộc", 12), ("Quy tắc nhập dữ liệu", 90)])

        bo_dem = io.BytesIO()
        wb.save(bo_dem)
        return bo_dem.getvalue()

    @override
    def kiem_tra_du_lieu(
        self, cac_dong: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[LoiDongExcel]]:
        ds_ma_sp_file = {
            _chuan_hoa_chuoi(dong.get("ma_sp"))
            for _, dong in cac_dong
            if _chuan_hoa_chuoi(dong.get("ma_sp"))
        }
        sp_theo_ma: dict[str, SanPham] = {}
        if ds_ma_sp_file:
            for sp in self._db.scalars(
                select(SanPham).where(SanPham.ma_sp.in_(ds_ma_sp_file))
            ):
                sp_theo_ma[sp.ma_sp] = sp

        da_xuat_hien: dict[str, int] = {}
        du_lieu_hop_le: list[dict[str, Any]] = []
        ds_loi: list[LoiDongExcel] = []

        for so_dong, dong in cac_dong:
            loi_dong_nay: list[LoiDongExcel] = []
            ma_sp = _chuan_hoa_chuoi(dong.get("ma_sp"))
            so_luong_raw = dong.get("so_luong_nhap")
            ghi_chu = _chuan_hoa_chuoi(dong.get("ghi_chu")) or None

            san_pham: SanPham | None = None
            if not ma_sp:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ma_sp", gia_tri=dong.get("ma_sp"),
                        nguyen_nhan="Mã sản phẩm không được để trống.",
                    )
                )
            else:
                if ma_sp in da_xuat_hien:
                    loi_dong_nay.append(
                        LoiDongExcel(
                            dong=so_dong, cot="ma_sp", gia_tri=ma_sp,
                            nguyen_nhan=f"Mã sản phẩm bị trùng với dòng {da_xuat_hien[ma_sp]} trong cùng file.",
                        )
                    )
                else:
                    da_xuat_hien[ma_sp] = so_dong

                san_pham = sp_theo_ma.get(ma_sp)
                if san_pham is None:
                    loi_dong_nay.append(
                        LoiDongExcel(
                            dong=so_dong, cot="ma_sp", gia_tri=ma_sp,
                            nguyen_nhan=f"Mã sản phẩm '{ma_sp}' không tồn tại trong hệ thống.",
                        )
                    )

            so_luong_nhap, loi_sl = _doc_so_nguyen(so_luong_raw)
            if loi_sl is not None:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="so_luong_nhap", gia_tri=so_luong_raw,
                        nguyen_nhan=f"Số lượng nhập không hợp lệ: {loi_sl}",
                    )
                )
            elif so_luong_nhap is not None and so_luong_nhap <= 0:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="so_luong_nhap", gia_tri=so_luong_nhap,
                        nguyen_nhan="Số lượng nhập phải là số nguyên dương lớn hơn 0.",
                    )
                )
            elif (
                so_luong_nhap is not None
                and san_pham is not None
                and san_pham.ton_kho + so_luong_nhap > TON_KHO_TOI_DA
            ):
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="so_luong_nhap", gia_tri=so_luong_nhap,
                        nguyen_nhan="Số lượng nhập làm tồn kho vượt giới hạn lưu trữ.",
                    )
                )

            if ghi_chu is not None and len(ghi_chu) > 255:
                loi_dong_nay.append(
                    LoiDongExcel(
                        dong=so_dong, cot="ghi_chu", gia_tri=ghi_chu[:40] + "...",
                        nguyen_nhan="Ghi chú vượt quá 255 ký tự.",
                    )
                )

            if loi_dong_nay:
                ds_loi.extend(loi_dong_nay)
            elif san_pham is not None and so_luong_nhap is not None:
                du_lieu_hop_le.append(
                    {
                        "dong": so_dong,
                        "ma_sp": san_pham.ma_sp,
                        "ten_sp": san_pham.ten_sp,
                        "ton_truoc": san_pham.ton_kho,
                        "so_luong_nhap": so_luong_nhap,
                        "ton_du_kien": san_pham.ton_kho + so_luong_nhap,
                        "ghi_chu": ghi_chu,
                    }
                )

        return du_lieu_hop_le, ds_loi

    @override
    def thuc_thi_xac_nhan(
        self,
        lo_import: LoImport,
        du_lieu_xem_truoc: list[dict[str, Any]],
        ma_nv: str,
    ) -> list[dict[str, Any]]:
        """Khóa toàn bộ SP theo thứ tự mã, đối chiếu tồn trước với snapshot preview và cộng kho."""
        ds_ma_sp = [d["ma_sp"] for d in du_lieu_xem_truoc]
        try:
            ds_sp = self._dich_vu_kho.khoa_nhieu_san_pham(ds_ma_sp)
        except KhongTimThayDuLieu as loi:
            raise LoiNghiepVu(
                f"Dữ liệu thay đổi sau khi xem trước: {loi.thong_bao} Vui lòng xem trước lại.",
                ma_loi_http=409,
                du_lieu_bo_sung={"yeu_cau_preview_lai": True},
            ) from loi

        sp_theo_ma = {sp.ma_sp: sp for sp in ds_sp}

        # Kiểm tra nếu bất kỳ sản phẩm nào đã thay đổi tồn kho so với thời điểm xem trước
        ds_thay_doi: list[dict[str, Any]] = []
        for dong in du_lieu_xem_truoc:
            sp = sp_theo_ma[dong["ma_sp"]]
            if sp.ton_kho != dong["ton_truoc"]:
                ds_thay_doi.append(
                    {
                        "ma_sp": sp.ma_sp,
                        "ton_khi_xem_truoc": dong["ton_truoc"],
                        "ton_hien_tai": sp.ton_kho,
                    }
                )

        if ds_thay_doi:
            raise LoiNghiepVu(
                "Tồn kho của một số sản phẩm đã thay đổi sau khi xem trước. "
                "Vui lòng tải lại và xem trước mới trước khi xác nhận.",
                ma_loi_http=409,
                du_lieu_bo_sung={
                    "yeu_cau_preview_lai": True,
                    "san_pham_thay_doi": ds_thay_doi,
                },
            )

        ket_qua: list[dict[str, Any]] = []
        for dong in du_lieu_xem_truoc:
            sp = sp_theo_ma[dong["ma_sp"]]
            ghi_chu = dong.get("ghi_chu") or f"Nhập kho từ Excel (lô {lo_import.ma_lo})"
            ban_ghi_kho = self._dich_vu_kho.thay_doi_ton_kho_trong_giao_dich(
                san_pham=sp,
                loai_giao_dich=LoaiGiaoDichKho.NHAP_EXCEL,
                so_luong_thay_doi=dong["so_luong_nhap"],
                ma_nv=ma_nv,
                ma_lo=lo_import.ma_lo,
                ghi_chu=ghi_chu,
            )
            ket_qua.append(
                {
                    "dong": dong["dong"],
                    "ma_sp": sp.ma_sp,
                    "ten_sp": sp.ten_sp,
                    "ton_truoc": ban_ghi_kho.ton_truoc,
                    "so_luong_nhap": dong["so_luong_nhap"],
                    "ton_sau": ban_ghi_kho.ton_sau,
                    "ghi_chu": ghi_chu,
                }
            )
        return ket_qua


class DichVuImportExcel(DichVuCoSo):
    """Điều phối tải mẫu, xem trước, xác nhận và tra cứu lô import Excel."""

    def __init__(self, db: Session, tai_khoan: TaiKhoan | None = None) -> None:
        super().__init__(db)
        self._tai_khoan = tai_khoan
        self._dich_vu_kho = DichVuKho(db)

    def _lay_bo_xu_ly(self, loai_import: LoaiImportExcel) -> BoXuLyExcelCoSo:
        if loai_import == LoaiImportExcel.TAO_SAN_PHAM:
            return BoXuLyImportSanPham(self._db)
        if loai_import == LoaiImportExcel.NHAP_THEM_HANG:
            return BoXuLyImportNhapKho(self._db)
        raise LoiNghiepVu("Loại import Excel không được hỗ trợ.", ma_loi_http=400)

    @staticmethod
    def _tao_ma_lo_mac_dinh(loai_import: LoaiImportExcel) -> str:
        tien_to = "LO-SP" if loai_import == LoaiImportExcel.TAO_SAN_PHAM else "LO-NK"
        ngay = datetime.now(timezone.utc).strftime("%Y%m%d")
        return f"{tien_to}-{ngay}-{uuid4().hex[:6].upper()}"

    @staticmethod
    def _chuan_hoa_ma_lo(ma_lo: str | None, loai_import: LoaiImportExcel) -> str:
        if ma_lo is None or not ma_lo.strip():
            return DichVuImportExcel._tao_ma_lo_mac_dinh(loai_import)
        ma_sach = ma_lo.strip()
        if not RE_MA_LO.fullmatch(ma_sach):
            raise LoiNghiepVu(
                "Mã lô phải từ 1 đến 40 ký tự, không chứa khoảng trắng hoặc dấu '/'.",
                ma_loi_http=422,
            )
        return ma_sach

    @staticmethod
    def _doc_json_list(chuoi_json: str | None) -> list[dict[str, Any]]:
        if not chuoi_json:
            return []
        return json.loads(chuoi_json)

    def tao_file_mau(self, loai_import: LoaiImportExcel) -> tuple[str, bytes]:
        """Sinh file mẫu .xlsx tương ứng với loại import."""
        bo_xu_ly = self._lay_bo_xu_ly(loai_import)
        ten_file = (
            "mau_import_san_pham_moi.xlsx"
            if loai_import == LoaiImportExcel.TAO_SAN_PHAM
            else "mau_import_nhap_them_hang.xlsx"
        )
        return ten_file, bo_xu_ly.tao_file_mau()

    def _khoa_lo_import(self, ma_lo: str) -> LoImport | None:
        """Khóa dòng lo_import bằng FOR UPDATE và buộc nạp lại dữ liệu mới nhất từ CSDL (tránh Identity Map cũ)."""
        cau_lenh = (
            select(LoImport)
            .where(LoImport.ma_lo == ma_lo)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._db.scalar(cau_lenh)

    def xem_truoc_file(
        self,
        loai_import: LoaiImportExcel,
        ten_file: str,
        noi_dung: bytes,
        ma_lo_tuy_chon: str | None = None,
    ) -> XemTruocImportPhanHoi:
        """Đọc và kiểm tra toàn bộ file Excel; tuyệt đối không thay đổi bảng nghiệp vụ."""
        assert self._tai_khoan is not None
        bo_xu_ly = self._lay_bo_xu_ly(loai_import)
        ma_lo = self._chuan_hoa_ma_lo(ma_lo_tuy_chon, loai_import)
        ma_bam_file = hashlib.sha256(noi_dung).hexdigest()

        # Kiểm tra nhanh mã lô đã xác nhận chưa trước khi đọc file lớn
        lo_kiem_tra = self._db.get(LoImport, ma_lo)
        if lo_kiem_tra is not None and lo_kiem_tra.trang_thai == TrangThaiLoImport.CONFIRMED.value:
            raise TrungDuLieu(
                f"Mã lô '{ma_lo}' đã được xác nhận nhập trước đó, không thể dùng lại."
            )

        cac_dong = bo_xu_ly.doc_va_chuan_hoa_file(ten_file=ten_file, noi_dung=noi_dung)
        du_lieu_hop_le, ds_loi = bo_xu_ly.kiem_tra_du_lieu(cac_dong)

        tong_so_dong = len(cac_dong)
        so_dong_loi_duy_nhat = len({loi.dong for loi in ds_loi})
        so_dong_hop_le = tong_so_dong - so_dong_loi_duy_nhat
        trang_thai = (
            TrangThaiLoImport.INVALID if ds_loi else TrangThaiLoImport.PREVIEW
        )
        # Mỗi lần preview hợp lệ sinh một mã phiên UUID mới; preview lỗi vô hiệu hóa phiên cũ
        ma_phien_preview = str(uuid4()) if not ds_loi else None
        ds_loi_json_dicts = [loi.model_dump(mode="json") for loi in ds_loi]

        # Khóa dòng lo_import và nạp lại trạng thái mới nhất từ CSDL để tránh race condition với confirm
        try:
            lo_hien_co = self._khoa_lo_import(ma_lo)
            if lo_hien_co is not None and lo_hien_co.trang_thai == TrangThaiLoImport.CONFIRMED.value:
                self._db.rollback()
                raise TrungDuLieu(
                    f"Mã lô '{ma_lo}' đã được xác nhận nhập trước đó, không thể ghi đè."
                )

            if lo_hien_co is None:
                lo_hien_co = LoImport(
                    ma_lo=ma_lo,
                    loai_import=loai_import.value,
                    ten_file=ten_file[:255],
                    ma_bam_file=ma_bam_file,
                    ma_phien_preview=ma_phien_preview,
                    trang_thai=trang_thai.value,
                    ma_nv=self._tai_khoan.ma_nv,
                    tong_so_dong=tong_so_dong,
                    so_dong_hop_le=so_dong_hop_le,
                    so_dong_loi=so_dong_loi_duy_nhat,
                    du_lieu_xem_truoc_json=json.dumps(
                        du_lieu_hop_le if not ds_loi else [], ensure_ascii=False
                    ),
                    danh_sach_loi_json=json.dumps(ds_loi_json_dicts, ensure_ascii=False),
                    ket_qua_thuc_thi_json=None,
                )
                self._db.add(lo_hien_co)
            else:
                lo_hien_co.loai_import = loai_import.value
                lo_hien_co.ten_file = ten_file[:255]
                lo_hien_co.ma_bam_file = ma_bam_file
                lo_hien_co.ma_phien_preview = ma_phien_preview
                lo_hien_co.trang_thai = trang_thai.value
                lo_hien_co.ma_nv = self._tai_khoan.ma_nv
                lo_hien_co.ngay_tao = datetime.now(timezone.utc)
                lo_hien_co.ngay_xac_nhan = None
                lo_hien_co.tong_so_dong = tong_so_dong
                lo_hien_co.so_dong_hop_le = so_dong_hop_le
                lo_hien_co.so_dong_loi = so_dong_loi_duy_nhat
                lo_hien_co.du_lieu_xem_truoc_json = json.dumps(
                    du_lieu_hop_le if not ds_loi else [], ensure_ascii=False
                )
                lo_hien_co.danh_sach_loi_json = json.dumps(
                    ds_loi_json_dicts, ensure_ascii=False
                )
                lo_hien_co.ket_qua_thuc_thi_json = None

            self._luu_thay_doi(lo_hien_co)
        except IntegrityError as loi:
            self._db.rollback()
            raise TrungDuLieu(
                f"Mã lô '{ma_lo}' đang được xử lý đồng thời bởi yêu cầu khác, vui lòng thử lại."
            ) from loi
        except SQLAlchemyError:
            self._db.rollback()
            raise

        if ds_loi:
            raise LoiNghiepVu(
                f"File Excel có {so_dong_loi_duy_nhat} dòng lỗi ({len(ds_loi)} chi tiết lỗi). "
                "Chưa có dữ liệu kho hay sản phẩm nào bị thay đổi; vui lòng sửa file và tải lại.",
                ma_loi_http=422,
                du_lieu_bo_sung={
                    "ma_lo": ma_lo,
                    "loai_import": loai_import.value,
                    "trang_thai": TrangThaiLoImport.INVALID.value,
                    "tong_so_dong": tong_so_dong,
                    "so_dong_hop_le": so_dong_hop_le,
                    "so_dong_loi": so_dong_loi_duy_nhat,
                    "danh_sach_loi": ds_loi_json_dicts,
                },
            )

        assert ma_phien_preview is not None
        return XemTruocImportPhanHoi(
            ma_lo=ma_lo,
            loai_import=loai_import,
            trang_thai=TrangThaiLoImport.PREVIEW,
            ten_file=lo_hien_co.ten_file,
            ma_bam_file=ma_bam_file,
            ma_phien_preview=ma_phien_preview,
            tong_so_dong=tong_so_dong,
            so_dong_hop_le=so_dong_hop_le,
            so_dong_loi=0,
            du_lieu_xem_truoc=du_lieu_hop_le,
            thong_bao=(
                "File hợp lệ. Dữ liệu nghiệp vụ chưa thay đổi; "
                f"gọi POST /api/imports/{ma_lo}/confirm kèm ma_bam_file và ma_phien_preview để xác nhận."
            ),
        )

    def xac_nhan_lo(
        self,
        ma_lo: str,
        du_lieu: XacNhanImportYeuCau,
    ) -> LoImportChiTietPhanHoi:
        """Xác nhận đúng phiên xem trước mới nhất trong một giao dịch nguyên tử (atomic)."""
        assert self._tai_khoan is not None
        try:
            lo_import = self._khoa_lo_import(ma_lo)
            if lo_import is None:
                raise KhongTimThayDuLieu(f"Không tìm thấy lô import '{ma_lo}'.")

            if lo_import.loai_import == LoaiImportExcel.SUPERSTORE.value:
                raise LoiNghiepVu(
                    f"Lô '{ma_lo}' là lô Import Dataset Superstore; vui lòng xác nhận qua "
                    f"POST /api/imports/superstore/{ma_lo}/confirm.",
                    ma_loi_http=400,
                )

            if lo_import.trang_thai == TrangThaiLoImport.CONFIRMED.value:
                raise TrungDuLieu(
                    f"Lô import '{ma_lo}' đã được xác nhận trước đó, không thể nhập trùng."
                )
            if lo_import.trang_thai != TrangThaiLoImport.PREVIEW.value:
                raise LoiNghiepVu(
                    f"Lô import '{ma_lo}' đang ở trạng thái {lo_import.trang_thai}, không thể xác nhận.",
                    ma_loi_http=409,
                )
            if not lo_import.ma_phien_preview:
                raise LoiNghiepVu(
                    "Lô xem trước cũ chưa có mã phiên xác nhận (ma_phien_preview). "
                    "Vui lòng thực hiện xem trước lại trước khi xác nhận.",
                    ma_loi_http=409,
                    du_lieu_bo_sung={"yeu_cau_preview_lai": True},
                )
            if lo_import.ma_phien_preview != du_lieu.ma_phien_preview:
                raise LoiNghiepVu(
                    "Mã phiên xem trước (ma_phien_preview) đã cũ hoặc không khớp. "
                    "Vui lòng sử dụng thông tin từ phiên xem trước mới nhất.",
                    ma_loi_http=409,
                    du_lieu_bo_sung={"yeu_cau_preview_lai": True},
                )
            if lo_import.ma_bam_file != du_lieu.ma_bam_file:
                raise LoiNghiepVu(
                    "Mã băm file (ma_bam_file) không khớp với phiên xem trước hiện tại. "
                    "Vui lòng xem trước lại trước khi xác nhận.",
                    ma_loi_http=409,
                )

            du_lieu_xem_truoc = self._doc_json_list(lo_import.du_lieu_xem_truoc_json)
            if not du_lieu_xem_truoc:
                raise LoiNghiepVu(
                    "Không có dữ liệu xem trước hợp lệ để xác nhận.",
                    ma_loi_http=409,
                )

            bo_xu_ly = self._lay_bo_xu_ly(LoaiImportExcel(lo_import.loai_import))
            ket_qua_thuc_thi = bo_xu_ly.thuc_thi_xac_nhan(
                lo_import=lo_import,
                du_lieu_xem_truoc=du_lieu_xem_truoc,
                ma_nv=self._tai_khoan.ma_nv,
            )

            lo_import.trang_thai = TrangThaiLoImport.CONFIRMED.value
            lo_import.ngay_xac_nhan = datetime.now(timezone.utc)
            lo_import.ket_qua_thuc_thi_json = json.dumps(
                ket_qua_thuc_thi, ensure_ascii=False
            )
            self._luu_thay_doi(lo_import)
            return self.lay_theo_ma(ma_lo)
        except IntegrityError as loi:
            self._db.rollback()
            raise LoiNghiepVu(
                "Xung đột dữ liệu trong quá trình xác nhận lô import; toàn bộ lô đã được hoàn tác.",
                ma_loi_http=409,
            ) from loi
        except (LoiNghiepVu, SQLAlchemyError):
            self._db.rollback()
            raise

    @override
    def lay_danh_sach(
        self,
        loai_import: LoaiImportExcel | None = None,
        trang_thai: TrangThaiLoImport | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[LoImportTomTatPhanHoi]:
        """Tra cứu danh sách các lô import theo loại và trạng thái."""
        cau_lenh = select(LoImport)
        if loai_import is not None:
            cau_lenh = cau_lenh.where(LoImport.loai_import == loai_import.value)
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

    @override
    def lay_theo_ma(self, ma: str) -> LoImportChiTietPhanHoi:
        """Tra cứu chi tiết kết quả một lô import kèm danh sách giao dịch kho đã ghi nhận."""
        lo = self._db.get(LoImport, ma)
        if lo is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy lô import '{ma}'.")

        ds_loi_raw = self._doc_json_list(lo.danh_sach_loi_json)
        ds_loi: list[LoiDongExcel] = []
        for item in ds_loi_raw:
            if isinstance(item, dict) and "sheet" in item:
                cot_hien_thi = (
                    f"[{item.get('sheet', '')}] {item.get('cot', '')}".strip()
                    if item.get("cot")
                    else f"[{item.get('sheet', '')}]"
                )
                ds_loi.append(
                    LoiDongExcel(
                        dong=int(item.get("dong") or 0),
                        cot=cot_hien_thi,
                        gia_tri=item.get("gia_tri"),
                        nguyen_nhan=str(item.get("nguyen_nhan") or ""),
                    )
                )
            else:
                ds_loi.append(LoiDongExcel.model_validate(item))

        ds_giao_dich = self._dich_vu_kho.lay_danh_sach(
            ma_lo=lo.ma_lo, sap_xep="asc", bo_qua=0, gioi_han=SO_DONG_TOI_DA
        )

        du_lieu_xem_truoc_raw = (
            json.loads(lo.du_lieu_xem_truoc_json) if lo.du_lieu_xem_truoc_json else []
        )
        if isinstance(du_lieu_xem_truoc_raw, dict):
            du_lieu_xem_truoc_sach = {
                k: v for k, v in du_lieu_xem_truoc_raw.items() if k != "staging_file"
            }
            du_lieu_xem_truoc = [du_lieu_xem_truoc_sach]
        else:
            du_lieu_xem_truoc = du_lieu_xem_truoc_raw

        ket_qua_raw = (
            json.loads(lo.ket_qua_thuc_thi_json) if lo.ket_qua_thuc_thi_json else []
        )
        ket_qua_thuc_thi = [ket_qua_raw] if isinstance(ket_qua_raw, dict) else ket_qua_raw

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
