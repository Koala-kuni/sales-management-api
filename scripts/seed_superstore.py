"""Script nạp toàn bộ dữ liệu từ data/Dataset_Superstore.xlsx vào 8 bảng PostgreSQL.

CẢNH BÁO QUAN TRỌNG:
- Script này thực thi `TRUNCATE ... RESTART IDENTITY CASCADE`, sẽ XÓA TOÀN BỘ dữ liệu hiện có
  bao gồm cả các bản ghi trong bảng `lich_su_kho` và `lo_import` (do CASCADE khóa ngoại).
- Chỉ dùng để nạp dữ liệu ban đầu trên CSDL thử nghiệm/mới tinh; KHÔNG chạy lại lên CSDL đang có
  dữ liệu vận hành. Để nâng cấp cấu trúc không mất dữ liệu, dùng `python -m scripts.migrate`.
- Logic đọc và chuẩn hóa dữ liệu được tái sử dụng trực tiếp từ `app/services/superstore_import.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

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


def nap_du_lieu_superstore(duong_dan_excel: Path) -> None:
    """Xóa dữ liệu cũ trên CSDL thử nghiệm và nạp toàn bộ dữ liệu đã chuẩn hóa VNĐ vào 8 bảng."""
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
