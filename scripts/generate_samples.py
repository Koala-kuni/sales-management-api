"""Script tạo bộ file Excel mẫu phục vụ import (hợp lệ & lỗi) và file báo cáo Excel mẫu
từ kịch bản nghiệm thu trên CSDL SQLite độc lập (không kết nối Neon).
"""

from __future__ import annotations

import os
import re
import secrets
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = secrets.token_hex(32)

from fastapi.testclient import TestClient

from app.core.security import bam_mat_khau
from app.database import Base, SessionLocal
from app.main import app
from app.models import KhachHang, LoaiSP, NhaCungCap, NhanVien, SanPham, TaiKhoan


def _tao_sqlite_ram():
    """Tạo SQLite trong RAM độc lập (không kết nối Neon) để chạy kịch bản sinh báo cáo mẫu."""
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def cau_hinh(db, _):
        db.execute("PRAGMA foreign_keys=ON")
        db.create_function("lower", 1, lambda s: s.lower() if s is not None else None, deterministic=True)
        db.create_function("regexp_replace", 4, lambda s, *_: re.sub(r"\s+", " ", s), deterministic=True)
        db.create_function("regexp", 2, lambda _, s: bool(s.strip()), deterministic=True)

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def doi_toan_tu(conn, cursor, sql, params, context, many):
        return sql.replace(" ~ '[^[:space:]]'", " REGEXP '[^[:space:]]'"), params

    return engine


def _ghi_workbook(duong_dan: Path, ten_sheet: str, tieu_de: list[str], cac_dong: list[list[object]]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ten_sheet

    fill_header = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    border = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )

    for col_idx, ten in enumerate(tieu_de, start=1):
        cell = ws.cell(row=1, column=col_idx, value=ten)
        cell.fill = fill_header
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 24
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for row in cac_dong:
        ws.append(row)

    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    wb.save(duong_dan)


def tao_file_import_mau(thu_muc_import: Path) -> None:
    """Sinh đầy đủ các file Excel hợp lệ và không hợp lệ cho cả 2 mẫu import."""
    # 1. Mẫu tạo sản phẩm mới - hợp lệ
    _ghi_workbook(
        thu_muc_import / "mau_tao_san_pham_hop_le.xlsx",
        "SanPhamMoi",
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [
            ["SP-EXCEL-001", "Kệ tài liệu 3 tầng văn phòng", "LSP01", "NCC002", 320000, 15],
            ["SP-EXCEL-002", "Chuột quang không dây Silent", "LSP02", "NCC003", 490000, 8],
            ["SP-EXCEL-003", "Bàn phím cơ gọn nhẹ 75%", "LSP02", "NCC003", 1250000, 0],
        ],
    )

    # 2. Mẫu tạo sản phẩm mới - không hợp lệ (nhiều lỗi khác nhau để demo báo lỗi dòng/cột)
    _ghi_workbook(
        thu_muc_import / "mau_tao_san_pham_loi.xlsx",
        "SanPhamMoi",
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [
            ["OFF-BI-10003350", "Bìa còng đã tồn tại trong CSDL", "LSP01", "NCC002", 120000, 5],
            ["SP-LOI-001", "Sản phẩm lặp mã lần 1", "LSP_SAI", "NCC002", -50000, 10],
            ["SP-LOI-001", "Sản phẩm lặp mã lần 2", "LSP01", "NCC_SAI", 150000.5, -3],
            ["", "", "LSP01", "NCC002", "không phải số", "abc"],
        ],
    )

    # 3. Mẫu nhập thêm hàng - hợp lệ (khớp kịch bản nghiệm thu LO-01)
    _ghi_workbook(
        thu_muc_import / "mau_nhap_them_hang_hop_le.xlsx",
        "NhapThemHang",
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [
            ["OFF-BI-10003350", 20, "Nhập bổ sung lô hàng LO-01"],
            ["TEC-AC-10003063", 5, "Nhập bổ sung lô hàng LO-01"],
        ],
    )

    # 4. Mẫu nhập thêm hàng - không hợp lệ (khớp ví dụ lỗi LO-01 trong Chuc_Nang_Them.md)
    _ghi_workbook(
        thu_muc_import / "mau_nhap_them_hang_loi.xlsx",
        "NhapThemHang",
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [
            ["OFF-BI-10003350", 20, "Dòng hợp lệ nhưng cả lô phải rollback"],
            ["TEC-AC-10003063", -5, "Số lượng âm phải bị từ chối"],
        ],
    )

    # 5. Mẫu sai cấu trúc cột
    _ghi_workbook(
        thu_muc_import / "mau_sai_cau_truc_cot.xlsx",
        "SaiCauTruc",
        ["ma_hang_sai", "so_luong_sai"],
        [["OFF-BI-10003350", 10]],
    )


def tao_bao_cao_mau_tu_kich_ban_nghiem_thu(
    thu_muc_import: Path,
    thu_muc_reports: Path,
) -> None:
    """Chạy trọn vẹn kịch bản nghiệm thu trên SQLite RAM rồi tải 2 file báo cáo Excel thật qua API."""
    engine = _tao_sqlite_ram()
    SessionLocal.configure(bind=engine)
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        nv1 = NhanVien(ma_nv="NV001", ho_ten="Nguyễn Văn An", chuc_vu="Quản trị hệ thống")
        nv2 = NhanVien(ma_nv="NV002", ho_ten="Trần Thị Bình", chuc_vu="Nhân viên bán hàng")
        tk1 = TaiKhoan(
            ma_tk="TK001",
            ten_dang_nhap="admin_demo",
            mat_khau_bam=bam_mat_khau("Demo21@local"),
            vai_tro="ADMIN",
            nhan_vien=nv1,
        )
        tk2 = TaiKhoan(
            ma_tk="TK002",
            ten_dang_nhap="staff_demo",
            mat_khau_bam=bam_mat_khau("Demo21@local"),
            vai_tro="STAFF",
            nhan_vien=nv2,
        )
        kh = KhachHang(ma_kh="KH001", ho_ten="Phạm Gia Huy", sdt="0912345678")
        lsp1 = LoaiSP(ma_loai_sp="LSP01", ten_loai_sp="Văn phòng phẩm")
        lsp2 = LoaiSP(ma_loai_sp="LSP02", ten_loai_sp="Thiết bị công nghệ")
        ncc2 = NhaCungCap(ma_ncc="NCC002", ten_ncc="Công ty VPP Toàn Cầu", sdt="0283800002")
        ncc3 = NhaCungCap(ma_ncc="NCC003", ten_ncc="Công ty Thiết bị Công nghệ Việt", sdt="0243800003")

        # Hai sản phẩm nghiệm thu có sẵn trong Superstore với tồn đầu mô phỏng 10 và 12
        sp1 = SanPham(
            ma_sp="OFF-BI-10003350",
            ten_sp="Bìa còng văn phòng Avery Heavy-Duty",
            ma_loai_sp="LSP01",
            ma_ncc="NCC002",
            don_gia=Decimal("150000"),
            ton_kho=10,
        )
        sp2 = SanPham(
            ma_sp="TEC-AC-10003063",
            ten_sp="Phụ kiện công nghệ Logitech Wireless",
            ma_loai_sp="LSP02",
            ma_ncc="NCC003",
            don_gia=Decimal("450000"),
            ton_kho=12,
        )
        db.add_all([tk1, tk2, kh, lsp1, lsp2, ncc2, ncc3, sp1, sp2])
        db.commit()

    try:
        with TestClient(app) as client:
            admin = {
                "Authorization": "Bearer "
                + client.post(
                    "/api/auth/login",
                    json={"ten_dang_nhap": "admin_demo", "mat_khau": "Demo21@local"},
                ).json()["access_token"]
            }
            staff = {
                "Authorization": "Bearer "
                + client.post(
                    "/api/auth/login",
                    json={"ten_dang_nhap": "staff_demo", "mat_khau": "Demo21@local"},
                ).json()["access_token"]
            }

            # 1. Khởi tạo tồn đầu (10 và 12)
            r_init = client.post("/api/inventory/init-opening-stock", headers=admin)
            assert r_init.status_code == 200, r_init.text

            # 2. Nhập lô Excel LO-01 (+20 cho OFF-BI-10003350, +5 cho TEC-AC-10003063)
            file_nhap = (thu_muc_import / "mau_nhap_them_hang_hop_le.xlsx").read_bytes()
            r_prev = client.post(
                "/api/imports/restock/preview",
                headers=admin,
                data={"ma_lo": "LO-01"},
                files={
                    "file": (
                        "mau_nhap_them_hang_hop_le.xlsx",
                        file_nhap,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
            assert r_prev.status_code == 200, r_prev.text
            r_conf = client.post(
                "/api/imports/LO-01/confirm",
                headers=admin,
                json={
                    "ma_bam_file": r_prev.json()["ma_bam_file"],
                    "ma_phien_preview": r_prev.json()["ma_phien_preview"],
                },
            )
            assert r_conf.status_code == 200, r_conf.text

            # 3. Bán 6 (DH-01) và bán 2 (DH-02) sản phẩm OFF-BI-10003350
            r_dh1 = client.post(
                "/api/orders",
                headers=staff,
                json={
                    "ma_dh": "DH-01",
                    "ma_kh": "KH001",
                    "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 6}],
                },
            )
            assert r_dh1.status_code == 201, r_dh1.text

            r_dh2 = client.post(
                "/api/orders",
                headers=staff,
                json={
                    "ma_dh": "DH-02",
                    "ma_kh": "KH001",
                    "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 2}],
                },
            )
            assert r_dh2.status_code == 201, r_dh2.text

            # 4. Hủy đơn DH-02 hoàn kho +2
            r_huy = client.put("/api/orders/DH-02/cancel", headers=admin)
            assert r_huy.status_code == 200, r_huy.text

            # 5. Tải 2 file báo cáo Excel mẫu
            thu_muc_reports.mkdir(parents=True, exist_ok=True)
            r_bc_kd = client.get("/api/reports/export/business", headers=admin)
            assert r_bc_kd.status_code == 200, r_bc_kd.text
            (thu_muc_reports / "bao_cao_kinh_doanh_mau.xlsx").write_bytes(r_bc_kd.content)

            r_bc_kho = client.get(
                "/api/reports/export/inventory",
                headers=admin,
                params={"nguong_ton_thap": 20},
            )
            assert r_bc_kho.status_code == 200, r_bc_kho.text
            (thu_muc_reports / "bao_cao_kho_mau.xlsx").write_bytes(r_bc_kho.content)
    finally:
        engine.dispose()


if __name__ == "__main__":
    thu_muc_import = THU_MUC_GOC / "data" / "samples" / "import"
    thu_muc_reports = THU_MUC_GOC / "data" / "samples" / "reports"
    tao_file_import_mau(thu_muc_import)
    tao_bao_cao_mau_tu_kich_ban_nghiem_thu(thu_muc_import, thu_muc_reports)
    print("Đã tạo thành công bộ file Excel mẫu import và báo cáo tại data/samples/!")
