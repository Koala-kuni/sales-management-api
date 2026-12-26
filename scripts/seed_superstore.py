"""Script nạp toàn bộ dữ liệu từ data/Dataset_Superstore.xlsx vào 8 bảng PostgreSQL.

CẢNH BÁO QUAN TRỌNG:
- Script này thực thi `TRUNCATE ... RESTART IDENTITY CASCADE`, sẽ XÓA TOÀN BỘ dữ liệu hiện có
  bao gồm cả các bản ghi trong bảng `lich_su_kho` và `lo_import` (do CASCADE khóa ngoại).
- Chỉ dùng để nạp dữ liệu ban đầu trên CSDL thử nghiệm/mới tinh; KHÔNG chạy lại lên CSDL đang có
  dữ liệu vận hành. Để nâng cấp cấu trúc không mất dữ liệu, dùng `python -m scripts.migrate`.
- Lưu ý về ngày đơn hàng (NgayDH): các ô trong Dataset_Superstore.xlsx chỉ chứa ngày (00:00:00)
  không kèm múi giờ; khi lưu dưới dạng 00:00:00 UTC sẽ tương ứng 07:00:00 Asia/Ho_Chi_Minh,
  giữ nguyên tuyệt đối ngày nghiệp vụ gốc (04/01/2011 - 31/12/2014).
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
from sqlalchemy import insert, text
from sqlalchemy.exc import SQLAlchemyError

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

from app.core.security import bam_mat_khau
from app.database import SessionLocal, khoi_tao_csdl
from app.models import (
    ChiTietDonHang,
    DonHang,
    KhachHang,
    LoaiSP,
    NhaCungCap,
    NhanVien,
    SanPham,
    TaiKhoan,
)

TY_GIA_VND = 26_000
KICH_THUOC_LO = 1_000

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
    "Office Supplies": "NCC002",
    "Technology": "NCC003",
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

def doc_sheet_dicts(wb: openpyxl.Workbook, ten_sheet: str) -> list[dict[str, Any]]:
    """Đọc toàn bộ dòng của một sheet thành danh sách dict theo tiêu đề cột."""
    ws = wb[ten_sheet]
    iter_dong = ws.iter_rows(values_only=True)
    tieu_de = [str(cot).strip() for cot in next(iter_dong)]
    ket_qua: list[dict[str, Any]] = []
    for dong in iter_dong:
        if any(gia_tri is not None for gia_tri in dong):
            ket_qua.append(dict(zip(tieu_de, dong)))
    return ket_qua


def chen_theo_lo(db: Any, model: Any, ds_ban_ghi: list[dict[str, Any]]) -> None:
    """Chèn hàng loạt bản ghi theo từng lô để tối ưu tốc độ trên Neon."""
    for i in range(0, len(ds_ban_ghi), KICH_THUOC_LO):
        db.execute(insert(model), ds_ban_ghi[i : i + KICH_THUOC_LO])


def nap_du_lieu_superstore(duong_dan_excel: Path) -> None:
    """Xóa dữ liệu cũ và nạp toàn bộ dữ liệu đã chuẩn hóa VNĐ vào 8 bảng trên Neon."""
    print(f"Đang đọc dữ liệu từ: {duong_dan_excel} ...")
    wb = openpyxl.load_workbook(duong_dan_excel, read_only=True, data_only=True)
    try:
        orders_rows = doc_sheet_dicts(wb, "Orders")
        lsp_rows = doc_sheet_dicts(wb, "LoaiSP")
        nv_rows = doc_sheet_dicts(wb, "NhanVien")
        sp_rows = doc_sheet_dicts(wb, "SanPham")
        kh_rows = doc_sheet_dicts(wb, "KhachHang")
        dh_rows = doc_sheet_dicts(wb, "DonHang")
    finally:
        wb.close()

    # 1. Chuẩn hóa Nhân viên (EMP001..EMP013 -> NV001..NV013, tên có dấu, giữ nguyên lương VNĐ)
    ds_nhan_vien: list[dict[str, Any]] = []
    for dong in nv_rows:
        ma_cu = str(dong["MaNV"]).strip()
        ma_nv, ho_ten, email, sdt, chuc_vu = ANH_XA_NHAN_VIEN[ma_cu]
        ds_nhan_vien.append(
            {
                "ma_nv": ma_nv,
                "ho_ten": ho_ten,
                "email": email,
                "sdt": sdt,
                "chuc_vu": chuc_vu,
                "luong_cb": Decimal(str(int(dong["Luong"]))),
                "dang_lam_viec": True,
            }
        )

    # 2. Tạo Tài khoản: NV001 (Admin), NV002..NV012 (Staff), chừa NV013 để test /register
    mat_khau_admin = bam_mat_khau("Admin@123")
    mat_khau_staff = bam_mat_khau("Staff@123")
    ds_tai_khoan: list[dict[str, Any]] = [
        {
            "ma_tk": "TK001",
            "ten_dang_nhap": "admin_01",
            "mat_khau_bam": mat_khau_admin,
            "vai_tro": "ADMIN",
            "dang_hoat_dong": True,
            "ma_nv": "NV001",
        }
    ]
    for stt in range(2, 13):
        ds_tai_khoan.append(
            {
                "ma_tk": f"TK{stt:03d}",
                "ten_dang_nhap": f"staff_{stt - 1:02d}",
                "mat_khau_bam": mat_khau_staff,
                "vai_tro": "STAFF",
                "dang_hoat_dong": True,
                "ma_nv": f"NV{stt:03d}",
            }
        )

    # 3. Chuẩn hóa Loại sản phẩm (LSP1..LSP17 -> LSP01..LSP17)
    anh_xa_loai_sp: dict[str, str] = {}
    ds_loai_sp: list[dict[str, Any]] = []
    for dong in lsp_rows:
        ma_cu = str(dong["MaLoaiSP"]).strip()
        so_loai = int(re.sub(r"\D", "", ma_cu))
        ma_moi = f"LSP{so_loai:02d}"
        anh_xa_loai_sp[ma_cu] = ma_moi
        ds_loai_sp.append(
            {
                "ma_loai_sp": ma_moi,
                "ten_loai_sp": " ".join(str(dong["TenLoaiSP"]).split()),
                "mo_ta": str(dong["MoTa"]).strip() if dong.get("MoTa") else None,
            }
        )

    # 4. Tổng hợp sheet Orders để tính đơn giá VNĐ (nhân 26,000), gộp CTDH trùng, lấy NCC và địa chỉ KH
    sp_ma_ncc: dict[str, str] = {}
    sp_gia_goc_usd: dict[str, list[float]] = defaultdict(list)
    kh_dia_chi: dict[str, str | None] = {}
    ctdh_gop: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"so_luong": 0, "sales_usd": 0.0}
    )

    for dong in orders_rows:
        ma_dh = str(dong["Order ID"]).strip()
        ma_sp = str(dong["Product ID"]).strip()
        ma_kh = str(dong["Customer ID"]).strip()
        nhom_hang = str(dong["Category"]).strip()
        so_luong = int(dong["Quantity"])
        sales_usd = float(dong["Sales"])
        chiet_khau = float(dong["Discount"])

        sp_ma_ncc[ma_sp] = NHOM_HANG_TO_NCC[nhom_hang]
        gia_goc_usd = (
            sales_usd / (so_luong * (1.0 - chiet_khau))
            if chiet_khau < 1.0
            else (sales_usd / so_luong)
        )
        sp_gia_goc_usd[ma_sp].append(gia_goc_usd)

        if ma_kh not in kh_dia_chi:
            cac_phan = [
                str(dong[cot]).strip()
                for cot in ("City", "State", "Country")
                if dong.get(cot)
            ]
            kh_dia_chi[ma_kh] = ", ".join(cac_phan)[:255] if cac_phan else None

        ctdh_gop[(ma_dh, ma_sp)]["so_luong"] += so_luong
        ctdh_gop[(ma_dh, ma_sp)]["sales_usd"] += sales_usd

    # 5. Chuẩn hóa Khách hàng (793 dòng)
    ds_khach_hang: list[dict[str, Any]] = []
    for dong in kh_rows:
        ma_kh = str(dong["MaKH"]).strip()
        ds_khach_hang.append(
            {
                "ma_kh": ma_kh,
                "ho_ten": " ".join(str(dong["TenKH"]).split())[:100],
                "sdt": None,
                "email": None,
                "dia_chi": kh_dia_chi.get(ma_kh),
            }
        )

    # 6. Chuẩn hóa Sản phẩm (1,862 dòng, đơn giá trung vị quy đổi VNĐ)
    ds_san_pham: list[dict[str, Any]] = []
    for dong in sp_rows:
        ma_sp = str(dong["MaSP"]).strip()
        ds_gia = sorted(sp_gia_goc_usd[ma_sp])
        gia_trung_vi_usd = ds_gia[len(ds_gia) // 2]
        don_gia_vnd = max(1, round(gia_trung_vi_usd * TY_GIA_VND))
        ds_san_pham.append(
            {
                "ma_sp": ma_sp,
                "ten_sp": " ".join(str(dong["TenSP"]).split())[:255],
                "ma_loai_sp": anh_xa_loai_sp[str(dong["MaLoaiSP"]).strip()],
                "ma_ncc": sp_ma_ncc[ma_sp],
                "don_gia": Decimal(str(don_gia_vnd)),
                "ton_kho": max(0, int(dong["TonKho"])),
                "dang_kinh_doanh": True,
            }
        )

    # 7. Chuẩn hóa Chi tiết đơn hàng (9,986 dòng) và cộng dồn thanh_tien cho từng đơn hàng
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

    # 8. Chuẩn hóa Đơn hàng (5,009 dòng)
    ds_don_hang: list[dict[str, Any]] = []
    for dong in dh_rows:
        ma_dh = str(dong["MaDH"]).strip()
        ngay_dh = dong["NgayDH"]
        if isinstance(ngay_dh, datetime):
            ngay_dh_utc = (
                ngay_dh.replace(tzinfo=timezone.utc) if ngay_dh.tzinfo is None else ngay_dh
            )
        else:
            ngay_dh_utc = datetime.fromisoformat(str(ngay_dh)).replace(tzinfo=timezone.utc)

        ma_nv_moi = ANH_XA_NHAN_VIEN[str(dong["MaNV"]).strip()][0]
        ds_don_hang.append(
            {
                "ma_dh": ma_dh,
                "ngay_dh": ngay_dh_utc,
                "thanh_tien": Decimal(str(tong_tien_don_hang[ma_dh])),
                "ma_kh": str(dong["MaKH"]).strip(),
                "ma_nv": ma_nv_moi,
                "trang_thai": "COMPLETED",
                "ngay_huy": None,
            }
        )

    # Khởi tạo đủ 8 bảng (nếu chưa có), xóa sạch dữ liệu test cũ rồi nạp mới trong 1 transaction
    khoi_tao_csdl()
    db = SessionLocal()
    try:
        print("Đang xóa dữ liệu thử nghiệm cũ trên 8 bảng...")
        db.execute(
            text(
                "TRUNCATE TABLE ctdh, don_hang, san_pham, nha_cung_cap, "
                "loai_sp, khach_hang, tai_khoan, nhan_vien RESTART IDENTITY CASCADE"
            )
        )

        print("Đang nạp dữ liệu vào PostgreSQL (Neon)...")
        chen_theo_lo(db, NhanVien, ds_nhan_vien)
        chen_theo_lo(db, TaiKhoan, ds_tai_khoan)
        chen_theo_lo(db, KhachHang, ds_khach_hang)
        chen_theo_lo(db, LoaiSP, ds_loai_sp)
        chen_theo_lo(db, NhaCungCap, DS_NHA_CUNG_CAP)
        chen_theo_lo(db, SanPham, ds_san_pham)
        chen_theo_lo(db, DonHang, ds_don_hang)
        chen_theo_lo(db, ChiTietDonHang, ds_ctdh)

        db.commit()
        tong_doanh_thu = sum(tong_tien_don_hang.values())
        print("\nNạp toàn bộ dữ liệu Dataset_Superstore.xlsx thành công!")
        print(f"- nhan_vien    : {len(ds_nhan_vien):,} dòng (NV001 -> NV013)")
        print(f"- tai_khoan    : {len(ds_tai_khoan):,} dòng (Admin: admin_01 / Admin@123 | Staff: staff_01..staff_11 / Staff@123)")
        print(f"- khach_hang   : {len(ds_khach_hang):,} dòng")
        print(f"- loai_sp      : {len(ds_loai_sp):,} dòng (LSP01 -> LSP17)")
        print(f"- nha_cung_cap : {len(DS_NHA_CUNG_CAP):,} dòng (NCC001 -> NCC003)")
        print(f"- san_pham     : {len(ds_san_pham):,} dòng")
        print(f"- don_hang     : {len(ds_don_hang):,} dòng (Tổng doanh thu: {tong_doanh_thu:,} VNĐ)")
        print(f"- ctdh         : {len(ds_ctdh):,} dòng")
        print("- Nhân viên chưa có tài khoản (để test /api/auth/register): NV013 (Đỗ Văn Phong)")
    except SQLAlchemyError as loi:
        db.rollback()
        print(f"Lỗi khi nạp dữ liệu lên Neon: {loi}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    duong_dan = THU_MUC_GOC / "data" / "Dataset_Superstore.xlsx"
    nap_du_lieu_superstore(duong_dan)