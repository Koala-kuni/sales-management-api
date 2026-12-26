"""Lớp dịch vụ xuất Báo cáo Kinh doanh và Báo cáo Kho ra file Excel (.xlsx) bằng openpyxl."""

from __future__ import annotations

import io
from datetime import date, datetime, timezone
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy.orm import Session

from app.core.thoi_gian import chuyen_sang_gio_nghiep_vu, lay_ten_mui_gio_nghiep_vu
from app.models.lich_su_kho import LoaiGiaoDichKho
from app.services.bao_cao import DichVuBaoCao
from app.services.bao_cao_kho import DichVuBaoCaoKho

# Bảng màu và định dạng thống nhất cho tất cả các trang tính báo cáo
_FILL_HEADER = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_FILL_SUBHEADER = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
_FILL_ZEBRA = PatternFill(start_color="F5F8FC", end_color="F5F8FC", fill_type="solid")
_FILL_TOTAL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")

_FONT_TITLE = Font(name="Calibri", size=15, bold=True, color="1F4E78")
_FONT_META = Font(name="Calibri", size=10, italic=True, color="404040")
_FONT_SECTION = Font(name="Calibri", size=11, bold=True, color="1F4E78")
_FONT_HEADER = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_FONT_DATA = Font(name="Calibri", size=11, color="000000")
_FONT_TOTAL = Font(name="Calibri", size=11, bold=True, color="000000")

_SIDE_THIN = Side(style="thin", color="BFBFBF")
_SIDE_MEDIUM = Side(style="medium", color="1F4E78")
_BORDER_CELL = Border(
    left=_SIDE_THIN, right=_SIDE_THIN, top=_SIDE_THIN, bottom=_SIDE_THIN
)
_BORDER_TOTAL = Border(
    left=_SIDE_THIN, right=_SIDE_THIN, top=_SIDE_MEDIUM, bottom=_SIDE_MEDIUM
)

_FMT_TIEN_VND = '#,##0" VNĐ"'
_FMT_SO_LUONG = "#,##0"
_FMT_CO_DAU = "+#,##0;-#,##0;0"

_TEN_LOAI_GD: dict[LoaiGiaoDichKho, str] = {
    LoaiGiaoDichKho.TON_DAU: "Ghi nhận tồn đầu",
    LoaiGiaoDichKho.NHAP_THU_CONG: "Nhập kho thủ công",
    LoaiGiaoDichKho.NHAP_EXCEL: "Nhập kho từ Excel",
    LoaiGiaoDichKho.BAN_HANG: "Xuất bán hàng",
    LoaiGiaoDichKho.HOAN_HUY_DON: "Hoàn kho do hủy đơn",
    LoaiGiaoDichKho.DIEU_CHINH: "Điều chỉnh kiểm kê",
}


class DichVuXuatBaoCaoExcel:
    """Chuyển đổi kết quả từ DichVuBaoCao và DichVuBaoCaoKho sang workbook .xlsx hoàn chỉnh."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._dich_vu_bao_cao = DichVuBaoCao(db)
        self._dich_vu_bao_cao_kho = DichVuBaoCaoKho(db)

    @staticmethod
    def _mo_ta_khoang_ngay(tu_ngay: date | None, den_ngay: date | None) -> str:
        if tu_ngay and den_ngay:
            return f"Từ ngày {tu_ngay.strftime('%d/%m/%Y')} đến ngày {den_ngay.strftime('%d/%m/%Y')}"
        if tu_ngay:
            return f"Từ ngày {tu_ngay.strftime('%d/%m/%Y')} đến hiện tại"
        if den_ngay:
            return f"Từ đầu dữ liệu đến ngày {den_ngay.strftime('%d/%m/%Y')}"
        return "Toàn bộ thời gian"

    @staticmethod
    def _ghi_dau_trang(
        ws: Worksheet,
        tieu_de: str,
        mo_ta_bo_loc: str,
        so_cot: int,
        thoi_diem_xuat: datetime,
    ) -> int:
        """Ghi khối tiêu đề tiếng Việt, khoảng thời gian, bộ lọc và trả về dòng bắt đầu bảng."""
        cot_cuoi = get_column_letter(max(so_cot, 2))
        ws.merge_cells(f"A1:{cot_cuoi}1")
        cell_title = ws["A1"]
        cell_title.value = tieu_de
        cell_title.font = _FONT_TITLE
        cell_title.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[1].height = 28

        ws.merge_cells(f"A2:{cot_cuoi}2")
        ws["A2"].value = mo_ta_bo_loc
        ws["A2"].font = _FONT_META
        ws.row_dimensions[2].height = 19

        ws.merge_cells(f"A3:{cot_cuoi}3")
        thoi_diem_local = chuyen_sang_gio_nghiep_vu(thoi_diem_xuat)
        ws["A3"].value = (
            f"Thời điểm xuất báo cáo: {thoi_diem_local.strftime('%d/%m/%Y %H:%M:%S')} "
            f"({lay_ten_mui_gio_nghiep_vu()})"
        )
        ws["A3"].font = _FONT_META
        ws.row_dimensions[3].height = 19

        return 5

    @staticmethod
    def _ghi_bang_du_lieu(
        ws: Worksheet,
        dong_header: int,
        cac_cot: list[tuple[str, str, str | None]],
        du_lieu: list[list[Any]],
        dong_tong: list[Any] | None = None,
        bat_bo_loc: bool = True,
        co_dinh_header: bool = True,
    ) -> int:
        """Ghi bảng có header màu, zebra striping, định dạng số/VNĐ, filter, freeze và dòng tổng."""
        so_cot = len(cac_cot)
        for col_idx, (tieu_de_cot, _, _) in enumerate(cac_cot, start=1):
            cell = ws.cell(row=dong_header, column=col_idx, value=tieu_de_cot)
            cell.fill = _FILL_HEADER
            cell.font = _FONT_HEADER
            cell.alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )
            cell.border = _BORDER_CELL
        ws.row_dimensions[dong_header].height = 26

        dong_hien_tai = dong_header + 1
        for stt_dong, hang in enumerate(du_lieu):
            to_mau_nen = stt_dong % 2 == 1
            for col_idx, gia_tri in enumerate(hang, start=1):
                _, can_le, dinh_dang = cac_cot[col_idx - 1]
                cell = ws.cell(row=dong_hien_tai, column=col_idx, value=gia_tri)
                cell.font = _FONT_DATA
                cell.border = _BORDER_CELL
                cell.alignment = Alignment(horizontal=can_le, vertical="center")
                if dinh_dang:
                    cell.number_format = dinh_dang
                if to_mau_nen:
                    cell.fill = _FILL_ZEBRA
            ws.row_dimensions[dong_hien_tai].height = 20
            dong_hien_tai += 1

        dong_du_lieu_cuoi = max(dong_header, dong_hien_tai - 1)

        if dong_tong is not None:
            for col_idx, gia_tri in enumerate(dong_tong, start=1):
                _, can_le, dinh_dang = cac_cot[col_idx - 1]
                cell = ws.cell(row=dong_hien_tai, column=col_idx, value=gia_tri)
                cell.fill = _FILL_TOTAL
                cell.font = _FONT_TOTAL
                cell.border = _BORDER_TOTAL
                cell.alignment = Alignment(horizontal=can_le, vertical="center")
                if dinh_dang and isinstance(gia_tri, (int, float)):
                    cell.number_format = dinh_dang
            ws.row_dimensions[dong_hien_tai].height = 23
            dong_hien_tai += 1

        if bat_bo_loc and du_lieu:
            ws.auto_filter.ref = (
                f"A{dong_header}:{get_column_letter(so_cot)}{dong_du_lieu_cuoi}"
            )
        if co_dinh_header:
            ws.freeze_panes = f"A{dong_header + 1}"

        return dong_hien_tai

    @staticmethod
    def _tu_dong_do_rong_cot(
        ws: Worksheet,
        min_width: int = 12,
        max_width: int = 44,
        dong_bat_dau: int = 4,
    ) -> None:
        """Tính độ rộng cột phù hợp nội dung để không bị cắt chữ hoặc hiện ###."""
        for col_idx in range(1, ws.max_column + 1):
            do_rong_lon_nhat = min_width
            for row_idx in range(dong_bat_dau, ws.max_row + 1):
                gia_tri = ws.cell(row=row_idx, column=col_idx).value
                if gia_tri is None:
                    continue
                chuoi = f"{gia_tri:,} VNĐ" if isinstance(gia_tri, int) else str(gia_tri)
                do_rong_lon_nhat = max(do_rong_lon_nhat, len(chuoi) + 4)
            ws.column_dimensions[get_column_letter(col_idx)].width = min(
                do_rong_lon_nhat, max_width
            )

    def xuat_bao_cao_kinh_doanh(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        gioi_han_top_sp: int = 20,
    ) -> tuple[str, bytes]:
        """Xuất báo cáo kinh doanh 4 sheet từ DichVuBaoCao hiện có (chỉ tính đơn COMPLETED)."""
        # Tái sử dụng trực tiếp logic JSON của DichVuBaoCao
        doanh_thu = self._dich_vu_bao_cao.thong_ke_doanh_thu(
            tu_ngay=tu_ngay, den_ngay=den_ngay, nhom_theo="day"
        )
        top_san_pham = self._dich_vu_bao_cao.thong_ke_top_san_pham(
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            sap_xep_theo="doanh_thu",
            gioi_han=gioi_han_top_sp,
        )
        hieu_suat_nv = self._dich_vu_bao_cao.thong_ke_hieu_suat_nhan_vien(
            tu_ngay=tu_ngay, den_ngay=den_ngay
        )
        theo_loai_sp = self._dich_vu_bao_cao.thong_ke_theo_loai_sp(
            tu_ngay=tu_ngay, den_ngay=den_ngay
        )

        thoi_diem_xuat = datetime.now(timezone.utc)
        mo_ta_loc = (
            f"Khoảng thời gian: {self._mo_ta_khoang_ngay(tu_ngay, den_ngay)} | "
            f"Quy tắc: Doanh thu chỉ tính đơn COMPLETED | Top sản phẩm: {gioi_han_top_sp}"
        )

        wb = openpyxl.Workbook()

        # --- Sheet 1: Tổng quan ---
        ws_tq = wb.active
        ws_tq.title = "Tổng quan"
        dong_bd = self._ghi_dau_trang(
            ws_tq, "BÁO CÁO KINH DOANH - TỔNG QUAN", mo_ta_loc, 5, thoi_diem_xuat
        )
        cac_chi_so = [
            ["Tổng doanh thu (đơn COMPLETED)", doanh_thu.tong_doanh_thu, _FMT_TIEN_VND],
            ["Số đơn hoàn thành", doanh_thu.so_don_hoan_thanh, _FMT_SO_LUONG],
            ["Số đơn đã hủy (không tính doanh thu)", doanh_thu.so_don_da_huy, _FMT_SO_LUONG],
            ["Giá trị trung bình mỗi đơn hoàn thành", doanh_thu.gia_tri_trung_binh_don, _FMT_TIEN_VND],
        ]
        # Ghi bảng KPI tổng quan
        ws_tq.cell(row=dong_bd, column=1, value="Chỉ tiêu kinh doanh").fill = _FILL_HEADER
        ws_tq.cell(row=dong_bd, column=1).font = _FONT_HEADER
        ws_tq.cell(row=dong_bd, column=1).alignment = Alignment(horizontal="center", vertical="center")
        ws_tq.cell(row=dong_bd, column=1).border = _BORDER_CELL
        ws_tq.cell(row=dong_bd, column=2, value="Giá trị").fill = _FILL_HEADER
        ws_tq.cell(row=dong_bd, column=2).font = _FONT_HEADER
        ws_tq.cell(row=dong_bd, column=2).alignment = Alignment(horizontal="center", vertical="center")
        ws_tq.cell(row=dong_bd, column=2).border = _BORDER_CELL
        ws_tq.row_dimensions[dong_bd].height = 24

        dong_cur = dong_bd + 1
        for ten_chi_tieu, gia_tri, dinh_dang in cac_chi_so:
            c1 = ws_tq.cell(row=dong_cur, column=1, value=ten_chi_tieu)
            c1.font = _FONT_DATA
            c1.border = _BORDER_CELL
            c2 = ws_tq.cell(row=dong_cur, column=2, value=gia_tri)
            c2.font = _FONT_TOTAL
            c2.border = _BORDER_CELL
            c2.alignment = Alignment(horizontal="right", vertical="center")
            c2.number_format = dinh_dang
            ws_tq.row_dimensions[dong_cur].height = 21
            dong_cur += 1

        # Bảng bổ trợ doanh thu theo loại sản phẩm ngay dưới Tổng quan
        dong_loai = dong_cur + 2
        ws_tq.cell(
            row=dong_loai - 1, column=1, value="PHÂN BỔ DOANH THU THEO LOẠI SẢN PHẨM"
        ).font = _FONT_SECTION
        self._ghi_bang_du_lieu(
            ws_tq,
            dong_header=dong_loai,
            cac_cot=[
                ("Mã loại SP", "center", None),
                ("Tên loại sản phẩm", "left", None),
                ("Số đơn hàng", "right", _FMT_SO_LUONG),
                ("Tổng SL bán", "right", _FMT_SO_LUONG),
                ("Tổng doanh thu (VNĐ)", "right", _FMT_TIEN_VND),
            ],
            du_lieu=[
                [
                    loai.ma_loai_sp,
                    loai.ten_loai_sp,
                    loai.so_don_hang,
                    loai.tong_so_luong_ban,
                    loai.tong_doanh_thu,
                ]
                for loai in theo_loai_sp
            ],
            dong_tong=[
                "TỔNG CỘNG",
                f"{len(theo_loai_sp)} loại sản phẩm",
                # Dùng tổng số đơn COMPLETED duy nhất (một đơn có thể gồm nhiều loại SP)
                doanh_thu.so_don_hoan_thanh,
                sum(x.tong_so_luong_ban for x in theo_loai_sp),
                sum(x.tong_doanh_thu for x in theo_loai_sp),
            ],
            bat_bo_loc=False,
            co_dinh_header=False,
        )
        self._tu_dong_do_rong_cot(ws_tq, min_width=16)

        # --- Sheet 2: Doanh thu theo ngày ---
        ws_ngay = wb.create_sheet("Doanh thu theo ngày")
        dong_bd_ngay = self._ghi_dau_trang(
            ws_ngay, "DOANH THU THEO NGÀY", mo_ta_loc, 4, thoi_diem_xuat
        )
        self._ghi_bang_du_lieu(
            ws_ngay,
            dong_header=dong_bd_ngay,
            cac_cot=[
                ("STT", "center", _FMT_SO_LUONG),
                ("Ngày", "center", None),
                ("Số đơn hoàn thành", "right", _FMT_SO_LUONG),
                ("Doanh thu (VNĐ)", "right", _FMT_TIEN_VND),
            ],
            du_lieu=[
                [idx, ky.ky, ky.so_don_hoan_thanh, ky.doanh_thu]
                for idx, ky in enumerate(doanh_thu.chi_tiet_theo_ky, start=1)
            ],
            dong_tong=[
                "",
                "TỔNG CỘNG",
                doanh_thu.so_don_hoan_thanh,
                doanh_thu.tong_doanh_thu,
            ],
        )
        self._tu_dong_do_rong_cot(ws_ngay)

        # --- Sheet 3: Sản phẩm bán chạy ---
        ws_sp = wb.create_sheet("Sản phẩm bán chạy")
        dong_bd_sp = self._ghi_dau_trang(
            ws_sp, "SẢN PHẨM BÁN CHẠY", mo_ta_loc, 7, thoi_diem_xuat
        )
        self._ghi_bang_du_lieu(
            ws_sp,
            dong_header=dong_bd_sp,
            cac_cot=[
                ("Hạng", "center", _FMT_SO_LUONG),
                ("Mã SP", "center", None),
                ("Tên sản phẩm", "left", None),
                ("Loại sản phẩm", "left", None),
                ("Số lượng bán", "right", _FMT_SO_LUONG),
                ("Doanh thu (VNĐ)", "right", _FMT_TIEN_VND),
                ("Tồn kho hiện tại", "right", _FMT_SO_LUONG),
            ],
            du_lieu=[
                [
                    idx,
                    sp.ma_sp,
                    sp.ten_sp,
                    sp.ten_loai_sp,
                    sp.tong_so_luong_ban,
                    sp.tong_doanh_thu,
                    sp.ton_kho_hien_tai,
                ]
                for idx, sp in enumerate(top_san_pham, start=1)
            ],
            dong_tong=[
                "",
                "TỔNG CỘNG",
                f"{len(top_san_pham)} sản phẩm",
                "",
                sum(x.tong_so_luong_ban for x in top_san_pham),
                sum(x.tong_doanh_thu for x in top_san_pham),
                sum(x.ton_kho_hien_tai for x in top_san_pham),
            ],
        )
        self._tu_dong_do_rong_cot(ws_sp)

        # --- Sheet 4: Hiệu suất nhân viên ---
        ws_nv = wb.create_sheet("Hiệu suất nhân viên")
        dong_bd_nv = self._ghi_dau_trang(
            ws_nv, "HIỆU SUẤT BÁN HÀNG THEO NHÂN VIÊN", mo_ta_loc, 7, thoi_diem_xuat
        )
        tong_don_nv = sum(x.so_don_hoan_thanh for x in hieu_suat_nv)
        tong_dt_nv = sum(x.tong_doanh_thu for x in hieu_suat_nv)
        tb_chung_nv = round(tong_dt_nv / tong_don_nv) if tong_don_nv > 0 else 0
        self._ghi_bang_du_lieu(
            ws_nv,
            dong_header=dong_bd_nv,
            cac_cot=[
                ("Mã NV", "center", None),
                ("Họ tên nhân viên", "left", None),
                ("Chức vụ", "left", None),
                ("Trạng thái", "center", None),
                ("Số đơn hoàn thành", "right", _FMT_SO_LUONG),
                ("Tổng doanh thu (VNĐ)", "right", _FMT_TIEN_VND),
                ("Giá trị TB/đơn (VNĐ)", "right", _FMT_TIEN_VND),
            ],
            du_lieu=[
                [
                    nv.ma_nv,
                    nv.ho_ten,
                    nv.chuc_vu,
                    "Đang làm việc" if nv.dang_lam_viec else "Đã nghỉ",
                    nv.so_don_hoan_thanh,
                    nv.tong_doanh_thu,
                    nv.gia_tri_trung_binh_don,
                ]
                for nv in hieu_suat_nv
            ],
            dong_tong=[
                "TỔNG CỘNG",
                f"{len(hieu_suat_nv)} nhân viên",
                "",
                "",
                tong_don_nv,
                tong_dt_nv,
                tb_chung_nv,
            ],
        )
        self._tu_dong_do_rong_cot(ws_nv)

        bo_dem = io.BytesIO()
        wb.save(bo_dem)
        hau_to_ngay = chuyen_sang_gio_nghiep_vu(thoi_diem_xuat).strftime("%Y%m%d")
        return f"bao_cao_kinh_doanh_{hau_to_ngay}.xlsx", bo_dem.getvalue()

    def xuat_bao_cao_kho(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        ds_ma_sp: list[str] | None = None,
        nguong_ton_thap: int = 10,
    ) -> tuple[str, bytes]:
        """Xuất báo cáo kho 3 sheet từ dữ liệu chuẩn của DichVuBaoCaoKho."""
        bao_cao = self._dich_vu_bao_cao_kho.tao_bao_cao_kho(
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            ds_ma_sp=ds_ma_sp,
            nguong_ton_thap=nguong_ton_thap,
        )

        thoi_diem_xuat = datetime.now(timezone.utc)
        loc_sp_str = ", ".join(ds_ma_sp) if ds_ma_sp else "Tất cả sản phẩm"
        moc_local = chuyen_sang_gio_nghiep_vu(bao_cao.moc_du_lieu_som_nhat)
        mo_ta_loc = (
            f"Khoảng thời gian: {self._mo_ta_khoang_ngay(tu_ngay, den_ngay)} | "
            f"Sản phẩm: {loc_sp_str} | Ngưỡng cảnh báo: <= {nguong_ton_thap} | "
            f"Mốc đủ dữ liệu: {moc_local.strftime('%d/%m/%Y %H:%M')} ({lay_ten_mui_gio_nghiep_vu()})"
        )

        wb = openpyxl.Workbook()

        # --- Sheet 1: Xuất nhập tồn ---
        ws_xnt = wb.active
        ws_xnt.title = "Xuất nhập tồn"
        dong_bd_xnt = self._ghi_dau_trang(
            ws_xnt, "BÁO CÁO KHO - TỔNG HỢP XUẤT NHẬP TỒN", mo_ta_loc, 10, thoi_diem_xuat
        )
        self._ghi_bang_du_lieu(
            ws_xnt,
            dong_header=dong_bd_xnt,
            cac_cot=[
                ("STT", "center", _FMT_SO_LUONG),
                ("Mã SP", "center", None),
                ("Tên sản phẩm", "left", None),
                ("Loại sản phẩm", "left", None),
                ("Tồn đầu", "right", _FMT_SO_LUONG),
                ("Nhập", "right", _FMT_SO_LUONG),
                ("Xuất bán", "right", _FMT_SO_LUONG),
                ("Hoàn do hủy", "right", _FMT_SO_LUONG),
                ("Điều chỉnh", "right", _FMT_CO_DAU),
                ("Tồn cuối", "right", _FMT_SO_LUONG),
            ],
            du_lieu=[
                [
                    idx,
                    dong.ma_sp,
                    dong.ten_sp,
                    dong.ten_loai_sp,
                    dong.ton_dau,
                    dong.nhap,
                    dong.xuat_ban,
                    dong.hoan_huy,
                    dong.dieu_chinh,
                    dong.ton_cuoi,
                ]
                for idx, dong in enumerate(bao_cao.xuat_nhap_ton, start=1)
            ],
            dong_tong=[
                "",
                "TỔNG CỘNG",
                f"{len(bao_cao.xuat_nhap_ton)} sản phẩm",
                "",
                bao_cao.tong_hop.ton_dau,
                bao_cao.tong_hop.nhap,
                bao_cao.tong_hop.xuat_ban,
                bao_cao.tong_hop.hoan_huy,
                bao_cao.tong_hop.dieu_chinh,
                bao_cao.tong_hop.ton_cuoi,
            ],
        )
        self._tu_dong_do_rong_cot(ws_xnt)

        # --- Sheet 2: Nhật ký kho chi tiết ---
        ws_nk = wb.create_sheet("Nhật ký kho chi tiết")
        dong_bd_nk = self._ghi_dau_trang(
            ws_nk, "NHẬT KÝ BIẾN ĐỘNG TỒN KHO CHI TIẾT", mo_ta_loc, 12, thoi_diem_xuat
        )
        tong_thay_doi = sum(gd.so_luong_thay_doi for gd in bao_cao.nhat_ky_chi_tiet)
        self._ghi_bang_du_lieu(
            ws_nk,
            dong_header=dong_bd_nk,
            cac_cot=[
                ("STT", "center", _FMT_SO_LUONG),
                ("Mã LS", "center", _FMT_SO_LUONG),
                (f"Thời gian ({lay_ten_mui_gio_nghiep_vu()})", "center", None),
                ("Mã SP", "center", None),
                ("Tên sản phẩm", "left", None),
                ("Loại giao dịch", "left", None),
                ("Người thực hiện", "left", None),
                ("Tham chiếu (Đơn/Lô)", "center", None),
                ("Tồn trước", "right", _FMT_SO_LUONG),
                ("Thay đổi", "right", _FMT_CO_DAU),
                ("Tồn sau", "right", _FMT_SO_LUONG),
                ("Ghi chú", "left", None),
            ],
            du_lieu=[
                [
                    idx,
                    gd.ma_lich_su,
                    chuyen_sang_gio_nghiep_vu(gd.thoi_gian).strftime("%Y-%m-%d %H:%M:%S"),
                    gd.ma_sp,
                    gd.ten_sp or "",
                    _TEN_LOAI_GD.get(gd.loai_giao_dich, gd.loai_giao_dich.value),
                    f"{gd.ma_nv} - {gd.ten_nv}" if gd.ma_nv and gd.ten_nv else (gd.ma_nv or "Hệ thống"),
                    gd.ma_dh or gd.ma_lo or "—",
                    gd.ton_truoc,
                    gd.so_luong_thay_doi,
                    gd.ton_sau,
                    gd.ghi_chu or "",
                ]
                for idx, gd in enumerate(bao_cao.nhat_ky_chi_tiet, start=1)
            ],
            dong_tong=[
                "",
                "TỔNG CỘNG",
                f"{len(bao_cao.nhat_ky_chi_tiet)} giao dịch",
                "",
                "",
                "",
                "",
                "",
                "",
                tong_thay_doi,
                "",
                "",
            ],
        )
        self._tu_dong_do_rong_cot(ws_nk)

        # --- Sheet 3: Hàng dưới ngưỡng tồn kho ---
        ws_thap = wb.create_sheet("Hàng dưới ngưỡng tồn kho")
        dong_bd_thap = self._ghi_dau_trang(
            ws_thap,
            f"DANH SÁCH HÀNG DƯỚI NGƯỠNG TỒN KHO (<= {nguong_ton_thap})",
            mo_ta_loc,
            9,
            thoi_diem_xuat,
        )
        self._ghi_bang_du_lieu(
            ws_thap,
            dong_header=dong_bd_thap,
            cac_cot=[
                ("STT", "center", _FMT_SO_LUONG),
                ("Mã SP", "center", None),
                ("Tên sản phẩm", "left", None),
                ("Mã loại SP", "center", None),
                ("Mã NCC", "center", None),
                ("Đơn giá (VNĐ)", "right", _FMT_TIEN_VND),
                ("Tồn kho cuối kỳ", "right", _FMT_SO_LUONG),
                ("Ngưỡng cảnh báo", "right", _FMT_SO_LUONG),
                ("Trạng thái kinh doanh", "center", None),
            ],
            du_lieu=[
                [
                    idx,
                    sp.ma_sp,
                    sp.ten_sp,
                    sp.ma_loai_sp,
                    sp.ma_ncc,
                    sp.don_gia,
                    sp.ton_kho,
                    nguong_ton_thap,
                    "Đang kinh doanh" if sp.dang_kinh_doanh else "Ngừng bán",
                ]
                for idx, sp in enumerate(bao_cao.hang_duoi_nguong, start=1)
            ],
            dong_tong=[
                "",
                "TỔNG CỘNG",
                f"{len(bao_cao.hang_duoi_nguong)} sản phẩm dưới ngưỡng",
                "",
                "",
                "",
                sum(sp.ton_kho for sp in bao_cao.hang_duoi_nguong),
                "",
                "",
            ],
        )
        self._tu_dong_do_rong_cot(ws_thap)

        bo_dem = io.BytesIO()
        wb.save(bo_dem)
        hau_to_ngay = chuyen_sang_gio_nghiep_vu(thoi_diem_xuat).strftime("%Y%m%d")
        return f"bao_cao_kho_{hau_to_ngay}.xlsx", bo_dem.getvalue()
