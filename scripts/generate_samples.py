"""Script tái tạo các file báo cáo Excel mẫu trong data/samples/reports/ trên SQLite độc lập.

Lưu ý:
- Chỉ chạy trên SQLite trong RAM (không kết nối hoặc ảnh hưởng database PostgreSQL thật).
- Không ghi đè file data/Dataset_Superstore.xlsx hay các file của người dùng trong data/samples/import/.
"""

from __future__ import annotations

import os
import re
import secrets
import sys
from decimal import Decimal
from pathlib import Path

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


def tao_bao_cao_excel_mau(thu_muc_bao_cao: Path) -> None:
    """Sinh 2 file báo cáo Excel mẫu (kinh doanh & kho) qua API Export thực tế trên SQLite RAM."""
    engine = _tao_sqlite_ram()
    SessionLocal.configure(bind=engine)
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        nv_admin = NhanVien(ma_nv="NV001", ho_ten="Nguyễn Văn An", chuc_vu="Quản trị hệ thống")
        nv_staff = NhanVien(ma_nv="NV002", ho_ten="Trần Thị Bình", chuc_vu="Nhân viên bán hàng")
        db.add_all(
            [
                TaiKhoan(
                    ma_tk="TK001",
                    ten_dang_nhap="admin_01",
                    mat_khau_bam=bam_mat_khau("Admin@123"),
                    vai_tro="ADMIN",
                    nhan_vien=nv_admin,
                ),
                TaiKhoan(
                    ma_tk="TK002",
                    ten_dang_nhap="staff_01",
                    mat_khau_bam=bam_mat_khau("Staff@123"),
                    vai_tro="STAFF",
                    nhan_vien=nv_staff,
                ),
                KhachHang(ma_kh="KH001", ho_ten="Lê Minh Anh", sdt="0909123456"),
                LoaiSP(ma_loai_sp="LSP01", ten_loai_sp="Văn phòng phẩm"),
                LoaiSP(ma_loai_sp="LSP02", ten_loai_sp="Thiết bị công nghệ"),
                NhaCungCap(ma_ncc="NCC002", ten_ncc="Công ty Văn phòng phẩm Toàn Cầu", sdt="0283800002"),
                NhaCungCap(ma_ncc="NCC003", ten_ncc="Công ty Thiết bị Công nghệ Việt", sdt="0243800003"),
                SanPham(
                    ma_sp="OFF-BI-10003350",
                    ten_sp="Bìa còng văn phòng Avery Heavy-Duty",
                    ma_loai_sp="LSP01",
                    ma_ncc="NCC002",
                    don_gia=Decimal("150000"),
                    ton_kho=10,
                ),
                SanPham(
                    ma_sp="TEC-AC-10003063",
                    ten_sp="Phụ kiện công nghệ Logitech Wireless",
                    ma_loai_sp="LSP02",
                    ma_ncc="NCC003",
                    don_gia=Decimal("450000"),
                    ton_kho=12,
                ),
            ]
        )
        db.commit()

    try:
        with TestClient(app) as client:
            admin_token = client.post(
                "/api/auth/login",
                json={"ten_dang_nhap": "admin_01", "mat_khau": "Admin@123"},
            ).json()["access_token"]
            staff_token = client.post(
                "/api/auth/login",
                json={"ten_dang_nhap": "staff_01", "mat_khau": "Staff@123"},
            ).json()["access_token"]
            admin_hdr = {"Authorization": f"Bearer {admin_token}"}
            staff_hdr = {"Authorization": f"Bearer {staff_token}"}

            assert client.post("/api/inventory/init-opening-stock", headers=admin_hdr).status_code == 200
            assert (
                client.post(
                    "/api/products/OFF-BI-10003350/restock",
                    headers=admin_hdr,
                    json={"so_luong": 20, "ghi_chu": "Nhập kho bổ sung mẫu"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/products/TEC-AC-10003063/restock",
                    headers=admin_hdr,
                    json={"so_luong": 5, "ghi_chu": "Nhập kho bổ sung mẫu"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/orders",
                    headers=staff_hdr,
                    json={
                        "ma_dh": "DH-MAU-01",
                        "ma_kh": "KH001",
                        "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 6}],
                    },
                ).status_code
                == 201
            )
            assert (
                client.post(
                    "/api/orders",
                    headers=staff_hdr,
                    json={
                        "ma_dh": "DH-MAU-02",
                        "ma_kh": "KH001",
                        "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 2}],
                    },
                ).status_code
                == 201
            )
            assert client.put("/api/orders/DH-MAU-02/cancel", headers=admin_hdr).status_code == 200

            thu_muc_bao_cao.mkdir(parents=True, exist_ok=True)
            r_kd = client.get("/api/reports/export/business", headers=admin_hdr)
            assert r_kd.status_code == 200
            (thu_muc_bao_cao / "bao_cao_kinh_doanh_mau.xlsx").write_bytes(r_kd.content)

            r_kho = client.get(
                "/api/reports/export/inventory",
                headers=admin_hdr,
                params={"nguong_ton_thap": 20},
            )
            assert r_kho.status_code == 200
            (thu_muc_bao_cao / "bao_cao_kho_mau.xlsx").write_bytes(r_kho.content)
    finally:
        engine.dispose()


def main() -> None:
    thu_muc_bao_cao = THU_MUC_GOC / "data" / "samples" / "reports"
    tao_bao_cao_excel_mau(thu_muc_bao_cao)
    print(f"Đã tạo báo cáo Excel mẫu tại: {thu_muc_bao_cao}")


if __name__ == "__main__":
    main()
