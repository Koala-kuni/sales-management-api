"""Script khởi tạo database PostgreSQL Local với đủ 10 bảng và duy nhất 1 tài khoản Admin tối thiểu.

Mục đích:
- Tạo đủ 10 bảng (không xóa dữ liệu nếu bảng/dữ liệu đã tồn tại).
- Tạo đúng 1 nhân viên (NV001) và 1 tài khoản Admin (TK001 / admin_01 / Admin@123)
  trùng khớp với nhân viên/tài khoản quản trị của Dataset_Superstore.xlsx để không gây xung đột
  khi người dùng upload và xác nhận Import Dataset Superstore trực tiếp trên website (cổng 8000).
- Tuyệt đối không nạp sẵn dữ liệu nghiệp vụ giả và không xóa dữ liệu có sẵn.
"""

from __future__ import annotations

import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))


def xac_dinh_superstore_database_url(cli_url: str | None = None) -> str | None:
    """Ưu tiên --database-url > ENV DATABASE_URL > file .env tại thư mục gốc dự án."""
    if cli_url and cli_url.strip():
        return cli_url.strip()

    tu_env = os.getenv("DATABASE_URL")
    if tu_env and tu_env.strip():
        return tu_env.strip()

    duong_dan = THU_MUC_GOC / ".env"
    if duong_dan.is_file():
        gia_tri = dotenv_values(duong_dan).get("DATABASE_URL")
        if gia_tri and gia_tri.strip():
            return gia_tri.strip()

    return None


def khoi_tao_admin_toi_thieu_superstore(engine: Engine) -> dict[str, bool]:
    """Tạo đủ 10 bảng và khởi tạo đúng 1 Admin tối thiểu (idempotent, không xóa dữ liệu cũ)."""
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    os.environ.setdefault("JWT_SECRET_KEY", "init-superstore-placeholder-key-32ch")

    from app.core.security import bam_mat_khau
    from app.database import Base
    import app.models  # noqa: F401
    from app.models import NhanVien, TaiKhoan

    Base.metadata.create_all(bind=engine, checkfirst=True)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    tao_nv = False
    tao_tk = False
    with Session() as db:
        nv = db.get(NhanVien, "NV001")
        if nv is None:
            db.add(
                NhanVien(
                    ma_nv="NV001",
                    ho_ten="Nguyễn Văn An",
                    email="an.nv@superstore.vn",
                    sdt="0901000001",
                    chuc_vu="Quản trị hệ thống",
                    luong_cb=Decimal("0"),
                    dang_lam_viec=True,
                )
            )
            tao_nv = True
            db.flush()

        tk = db.get(TaiKhoan, "TK001")
        if tk is None:
            db.add(
                TaiKhoan(
                    ma_tk="TK001",
                    ten_dang_nhap="admin_01",
                    mat_khau_bam=bam_mat_khau("Admin@123"),
                    vai_tro="ADMIN",
                    dang_hoat_dong=True,
                    ma_nv="NV001",
                )
            )
            tao_tk = True

        db.commit()

    return {"da_tao_nv_admin": tao_nv, "da_tao_tk_admin": tao_tk}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Khởi tạo 10 bảng và tài khoản Admin tối thiểu cho PostgreSQL Local."
    )
    parser.add_argument(
        "--database-url",
        type=str,
        default=None,
        help="Chuỗi kết nối PostgreSQL Local (mặc định đọc từ biến môi trường hoặc .env).",
    )
    args = parser.parse_args()

    db_url = xac_dinh_superstore_database_url(cli_url=args.database_url)
    if not db_url:
        raise SystemExit(
            "Lỗi: Không tìm thấy DATABASE_URL trong --database-url, biến môi trường hoặc file .env."
        )

    url_thuong = db_url.lower()
    if "neon.tech" in url_thuong or "sslmode=require" in url_thuong:
        raise SystemExit("Bị chặn: Không cho phép chạy init_superstore_db trên kết nối Neon/SSL remote.")

    engine = create_engine(db_url, pool_pre_ping=True)
    try:
        kq = khoi_tao_admin_toi_thieu_superstore(engine)
    finally:
        engine.dispose()

    print("Khởi tạo database PostgreSQL Local (10 bảng + Admin tối thiểu) thành công!")
    print(f"- Nhân viên NV001 mới tạo : {kq['da_tao_nv_admin']}")
    print(f"- Tài khoản TK001 mới tạo : {kq['da_tao_tk_admin']}")
    print("- Đăng nhập Admin         : admin_01 / Admin@123")
    print("- Khởi động ứng dụng      : ./scripts/run.sh (hoặc python -m scripts.run)")
    print("- Địa chỉ truy cập        : http://127.0.0.1:8000/")


if __name__ == "__main__":
    main()
