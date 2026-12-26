"""Nạp 8 bảng trên PostgreSQL Local trống có tên kết thúc bằng _test.

Không xóa dữ liệu. Để chạy ứng dụng và tạo tồn đầu, dùng Import Superstore
trên giao diện sau khi khởi tạo Admin bằng scripts.init_superstore_db.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

from app.database import Base, SessionLocal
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
from app.services.superstore_import import (
    ANH_XA_NHAN_VIEN,
    DS_NHA_CUNG_CAP,
    KICH_THUOC_LO_SQL as KICH_THUOC_LO,
    NHOM_HANG_TO_NCC,
    TY_GIA_VND,
    chen_theo_lo_sql as chen_theo_lo,
    phan_tich_va_chuan_hoa_superstore,
    tao_danh_sach_tai_khoan_co_mat_khau,
)

__all__ = [
    "ANH_XA_NHAN_VIEN",
    "DS_NHA_CUNG_CAP",
    "KICH_THUOC_LO",
    "NHOM_HANG_TO_NCC",
    "TY_GIA_VND",
    "chen_theo_lo",
    "nap_du_lieu_superstore",
]


def kiem_tra_dich_seed(url: URL) -> None:
    """Từ chối cấu hình mơ hồ trước khi mở kết nối hoặc tạo bảng."""
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").endswith("_test")
        or set(url.query) - {"sslmode"}
    ):
        raise ValueError("Chỉ nạp thử trên PostgreSQL Local có tên database kết thúc bằng _test.")


def tao_bang_thu_nghiem_trong(db: Session) -> None:
    url = db.get_bind().url
    kiem_tra_dich_seed(url)
    ten_db, local = db.execute(text(
        "SELECT current_database(), inet_server_addr() IS NULL OR "
        "inet_server_addr() IN (inet '127.0.0.1', inet '::1')"
    )).one()
    if ten_db != url.database or not local:
        raise ValueError("Kết nối thực tế không khớp database thử nghiệm cục bộ.")
    Base.metadata.create_all(db.connection())
    kiem_tra_bang_trong(db)


def kiem_tra_bang_trong(db: Session) -> None:
    for bang in Base.metadata.sorted_tables:
        if db.scalar(select(bang.select().exists())):
            raise ValueError(f"Bảng {bang.name} đã có dữ liệu. Dừng nạp thử.")


def nap_du_lieu_superstore(duong_dan_excel: Path) -> None:
    """Chỉ thêm dữ liệu trên database thử nghiệm trống, không reset."""
    with SessionLocal() as session:
        kiem_tra_dich_seed(session.get_bind().url)
    print(f"Đang đọc và chuẩn hóa dữ liệu từ: {duong_dan_excel} ...")
    noi_dung = duong_dan_excel.read_bytes()
    ket_qua = phan_tich_va_chuan_hoa_superstore(
        noi_dung=noi_dung, ten_file=duong_dan_excel.name
    )
    if not ket_qua.hop_le:
        chi_tiet = "; ".join(
            f"[{loi.sheet} d.{loi.dong}] {loi.nguyen_nhan}"
            for loi in ket_qua.danh_sach_loi[:10]
        )
        raise ValueError(
            f"Dataset Superstore có {ket_qua.tong_so_loi} lỗi kiểm tra: {chi_tiet}"
        )

    ds_tai_khoan = tao_danh_sach_tai_khoan_co_mat_khau(ket_qua.ds_tai_khoan_meta)

    db = SessionLocal()
    try:
        tao_bang_thu_nghiem_trong(db)
        print("Đang nạp dữ liệu vào PostgreSQL...")
        chen_theo_lo(db, NhanVien, ket_qua.ds_nhan_vien)
        chen_theo_lo(db, TaiKhoan, ds_tai_khoan)
        chen_theo_lo(db, KhachHang, ket_qua.ds_khach_hang)
        chen_theo_lo(db, LoaiSP, ket_qua.ds_loai_sp)
        chen_theo_lo(db, NhaCungCap, ket_qua.ds_nha_cung_cap)
        chen_theo_lo(db, SanPham, ket_qua.ds_san_pham)
        chen_theo_lo(db, DonHang, ket_qua.ds_don_hang)
        chen_theo_lo(db, ChiTietDonHang, ket_qua.ds_ctdh)

        db.commit()
        tk = ket_qua.thong_ke
        print("\nNạp toàn bộ dữ liệu Dataset_Superstore.xlsx thành công!")
        print(f"- nhan_vien    : {tk.nhan_vien:,} dòng (NV001 -> NV013)")
        print(f"- tai_khoan    : {tk.tai_khoan:,} dòng (Admin: admin_01 / Admin@123 | Staff: staff_01..staff_11 / Staff@123)")
        print(f"- khach_hang   : {tk.khach_hang:,} dòng")
        print(f"- loai_sp      : {tk.loai_san_pham:,} dòng (LSP01 -> LSP17)")
        print(f"- nha_cung_cap : {tk.nha_cung_cap:,} dòng (NCC001 -> NCC003)")
        print(f"- san_pham     : {tk.san_pham:,} dòng (Tổng tồn: {tk.tong_ton_kho:,})")
        print(f"- don_hang     : {tk.don_hang:,} dòng (Tổng doanh thu: {tk.tong_doanh_thu:,} VNĐ)")
        print(f"- ctdh         : {tk.chi_tiet_don_hang:,} dòng")
        print("- Nhân viên chưa có tài khoản (để test /api/auth/register): NV013 (Đỗ Văn Phong)")
    except SQLAlchemyError as loi:
        db.rollback()
        print(f"Lỗi khi nạp dữ liệu: {loi}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    duong_dan = THU_MUC_GOC / "data" / "Dataset_Superstore.xlsx"
    nap_du_lieu_superstore(duong_dan)
