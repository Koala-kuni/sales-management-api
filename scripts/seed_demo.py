"""Script khởi tạo môi trường demo PostgreSQL local độc lập cho đồ án IE221.

Mục đích:
- Chuẩn bị dữ liệu tham chiếu khớp 100% với các file Excel mẫu trong data/samples/import/
  (LSP01, LSP02, NCC001..NCC003, admin_01/Admin@123, staff_01/Staff@123, NV003 chưa có tài khoản, KH001, KH002).
- Chuẩn bị đúng 2 sản phẩm kịch bản nghiệm thu tổng tồn 41:
    OFF-BI-10003350 (tồn đầu 10), TEC-AC-10003063 (tồn đầu 12) kèm lịch sử TON_DAU.
- Chạy lại nhiều lần hoàn toàn idempotent (không xóa dữ liệu, không tạo bản ghi trùng).
- Chỉ cho phép --reset trên database demo local (fail-closed, tuyệt đối từ chối Neon/remote).
"""

from __future__ import annotations

import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import sessionmaker

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

from scripts.migrate import xac_dinh_database_url

_HOST_LOCAL_HOP_LE = {"localhost", "127.0.0.1", "::1", ""}


def kiem_tra_an_toan_reset_demo(database_url: str) -> None:
    """Fail-closed: chỉ cho phép --reset khi chắc chắn là database demo/test local."""
    url = make_url(database_url)
    url_thuong = database_url.lower()

    if "neon.tech" in url_thuong or "sslmode=require" in url_thuong:
        raise ValueError(
            "Từ chối reset: phát hiện cấu hình có dấu hiệu kết nối Neon/SSL remote."
        )

    host = (url.host or "").lower()
    if host not in _HOST_LOCAL_HOP_LE and not host.startswith("/tmp/") and not host.startswith("/private/tmp/"):
        raise ValueError(
            f"Từ chối reset: host '{host}' không phải môi trường PostgreSQL local được phép."
        )

    ten_db = (url.database or "").lower()
    if "demo" not in ten_db and "test" not in ten_db:
        raise ValueError(
            f"Từ chối reset: tên database '{url.database}' không chứa 'demo' hoặc 'test'. "
            "Chỉ cho phép reset database demo độc lập."
        )


def nap_du_lieu_demo_tren_engine(
    engine: Engine,
    reset: bool = False,
) -> dict[str, int]:
    """Khởi tạo đủ 10 bảng và nạp dữ liệu demo khớp bộ file Excel mẫu (idempotent)."""
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    os.environ.setdefault("JWT_SECRET_KEY", "demo-init-placeholder-key")

    from app.core.security import bam_mat_khau
    from app.database import Base
    import app.models  # noqa: F401
    from app.models import (
        KhachHang,
        LoaiSP,
        NhaCungCap,
        NhanVien,
        SanPham,
        TaiKhoan,
    )
    from app.services.kho import DichVuKho

    Base.metadata.create_all(bind=engine, checkfirst=True)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with Session() as db:
        if reset:
            dialect_name = engine.dialect.name
            if dialect_name == "postgresql":
                db.execute(
                    text(
                        "TRUNCATE TABLE lich_su_kho, lo_import, ctdh, don_hang, "
                        "san_pham, nha_cung_cap, loai_sp, khach_hang, tai_khoan, nhan_vien "
                        "RESTART IDENTITY CASCADE"
                    )
                )
            else:
                for ten_bang in (
                    "lich_su_kho",
                    "lo_import",
                    "ctdh",
                    "don_hang",
                    "san_pham",
                    "nha_cung_cap",
                    "loai_sp",
                    "khach_hang",
                    "tai_khoan",
                    "nhan_vien",
                ):
                    db.execute(text(f"DELETE FROM {ten_bang}"))
            db.commit()

        # 1. Nhân viên demo
        for nv in [
            NhanVien(
                ma_nv="NV001",
                ho_ten="Nguyễn Văn An",
                email="an.nv@demo.local",
                sdt="0901000001",
                chuc_vu="Quản trị hệ thống",
                luong_cb=Decimal("15000000"),
                dang_lam_viec=True,
            ),
            NhanVien(
                ma_nv="NV002",
                ho_ten="Trần Thị Bình",
                email="binh.tt@demo.local",
                sdt="0901000002",
                chuc_vu="Nhân viên bán hàng",
                luong_cb=Decimal("9000000"),
                dang_lam_viec=True,
            ),
            NhanVien(
                ma_nv="NV003",
                ho_ten="Lê Minh Cường",
                email="cuong.lm@demo.local",
                sdt="0901000003",
                chuc_vu="Nhân viên bán hàng",
                luong_cb=Decimal("8500000"),
                dang_lam_viec=True,
            ),
        ]:
            if db.get(NhanVien, nv.ma_nv) is None:
                db.add(nv)
        db.flush()

        # 2. Tài khoản Admin & Staff demo
        for tk in [
            TaiKhoan(
                ma_tk="TK001",
                ten_dang_nhap="admin_01",
                mat_khau_bam=bam_mat_khau("Admin@123"),
                vai_tro="ADMIN",
                dang_hoat_dong=True,
                ma_nv="NV001",
            ),
            TaiKhoan(
                ma_tk="TK002",
                ten_dang_nhap="staff_01",
                mat_khau_bam=bam_mat_khau("Staff@123"),
                vai_tro="STAFF",
                dang_hoat_dong=True,
                ma_nv="NV002",
            ),
        ]:
            if db.get(TaiKhoan, tk.ma_tk) is None:
                db.add(tk)

        # 3. Khách hàng demo (gồm KH001 có thông tin đầy đủ và KH002 khách lẻ tại quầy)
        for kh in [
            KhachHang(
                ma_kh="KH001",
                ho_ten="Phạm Gia Huy",
                sdt="0912345678",
                email="huy.pg@demo.local",
                dia_chi="TP. Thủ Đức, TP. Hồ Chí Minh",
            ),
            KhachHang(
                ma_kh="KH002",
                ho_ten="Khách lẻ tại quầy",
                sdt=None,
                email=None,
                dia_chi=None,
            ),
        ]:
            if db.get(KhachHang, kh.ma_kh) is None:
                db.add(kh)

        # 4. Loại sản phẩm tham chiếu (khớp data/samples/import/mau_tao_san_pham_hop_le.xlsx)
        for lsp in [
            LoaiSP(ma_loai_sp="LSP01", ten_loai_sp="Văn phòng phẩm", mo_ta="Dụng cụ văn phòng"),
            LoaiSP(ma_loai_sp="LSP02", ten_loai_sp="Thiết bị công nghệ", mo_ta="Phụ kiện và thiết bị"),
        ]:
            if db.get(LoaiSP, lsp.ma_loai_sp) is None:
                db.add(lsp)

        # 5. Nhà cung cấp tham chiếu (khớp data/samples/import/mau_tao_san_pham_hop_le.xlsx)
        for ncc in [
            NhaCungCap(
                ma_ncc="NCC001",
                ten_ncc="Công ty Cổ phần Nội thất SuperStore",
                email="noithat@demo.local",
                sdt="0283800001",
                dia_chi="Quận 7, TP. Hồ Chí Minh",
            ),
            NhaCungCap(
                ma_ncc="NCC002",
                ten_ncc="Công ty TNHH Văn phòng phẩm Toàn Cầu",
                email="vpp@demo.local",
                sdt="0283800002",
                dia_chi="TP. Thủ Đức, TP. Hồ Chí Minh",
            ),
            NhaCungCap(
                ma_ncc="NCC003",
                ten_ncc="Công ty Cổ phần Thiết bị Công nghệ Việt",
                email="congnghe@demo.local",
                sdt="0243800003",
                dia_chi="Quận Cầu Giấy, Hà Nội",
            ),
        ]:
            if db.get(NhaCungCap, ncc.ma_ncc) is None:
                db.add(ncc)
        db.flush()

        # 6. Hai sản phẩm kịch bản nghiệm thu tổng tồn 41 (tồn đầu 10 và 12)
        so_sp_moi = 0
        for sp in [
            SanPham(
                ma_sp="OFF-BI-10003350",
                ten_sp="Bìa còng văn phòng Avery Heavy-Duty",
                ma_loai_sp="LSP01",
                ma_ncc="NCC002",
                don_gia=Decimal("150000"),
                ton_kho=10,
                dang_kinh_doanh=True,
            ),
            SanPham(
                ma_sp="TEC-AC-10003063",
                ten_sp="Phụ kiện công nghệ Logitech Wireless",
                ma_loai_sp="LSP02",
                ma_ncc="NCC003",
                don_gia=Decimal("450000"),
                ton_kho=12,
                dang_kinh_doanh=True,
            ),
        ]:
            if db.get(SanPham, sp.ma_sp) is None:
                db.add(sp)
                so_sp_moi += 1
        db.commit()

        # 7. Khởi tạo lịch sử tồn đầu idempotent (nguon_ton_dau = HE_THONG)
        kq_ton_dau = DichVuKho(db).khoi_tao_ton_dau_hang_loat(
            ma_nv=None,
            ghi_chu="Ghi nhận tồn đầu môi trường demo nghiệm thu 41",
        )

    return {
        "so_san_pham_moi": so_sp_moi,
        "so_ton_dau_moi": kq_ton_dau.so_san_pham_da_khoi_tao,
        "so_ton_dau_bo_qua": kq_ton_dau.so_san_pham_bo_qua,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Khởi tạo dữ liệu demo PostgreSQL local cho 3 chức năng bổ sung (tổng tồn 41)."
    )
    parser.add_argument(
        "--database-url",
        type=str,
        default=None,
        help="Chuỗi kết nối PostgreSQL demo (ưu tiên: --database-url > ENV > .env).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Xóa sạch và nạp lại database demo (CHỈ cho phép trên database demo/test local).",
    )
    args = parser.parse_args()

    db_url = xac_dinh_database_url(cli_url=args.database_url)
    if not db_url:
        raise SystemExit(
            "Lỗi: Không tìm thấy DATABASE_URL từ --database-url, biến môi trường hoặc file .env."
        )

    if args.reset:
        try:
            kiem_tra_an_toan_reset_demo(db_url)
        except ValueError as loi:
            raise SystemExit(f"Bị chặn vì an toàn dữ liệu: {loi}") from loi

    engine = create_engine(db_url, pool_pre_ping=True)
    try:
        kq = nap_du_lieu_demo_tren_engine(engine, reset=args.reset)
    finally:
        engine.dispose()

    print("Khởi tạo môi trường demo PostgreSQL thành công!")
    print(f"- Sản phẩm nghiệm thu thêm mới : {kq['so_san_pham_moi']}")
    print(f"- Bản ghi TON_DAU mới          : {kq['so_ton_dau_moi']} (bỏ qua: {kq['so_ton_dau_bo_qua']})")
    print("- Tài khoản Admin demo         : admin_01 / Admin@123")
    print("- Tài khoản Staff demo         : staff_01 / Staff@123")
    print("- Sản phẩm nghiệm thu 41       : OFF-BI-10003350 (tồn 10), TEC-AC-10003063 (tồn 12)")


if __name__ == "__main__":
    main()
