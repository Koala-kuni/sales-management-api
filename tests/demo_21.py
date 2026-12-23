"""Chạy các mục 2.1 đến 2.5 trên máy, với dữ liệu thử tồn tại trong thời gian chạy."""

import os
import re
import secrets
import sys
from pathlib import Path

import uvicorn
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

THU_MUC_GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(THU_MUC_GOC))

# Chỉ dùng thông tin thử nghiệm trong tiến trình này, không kết nối Neon.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = secrets.token_hex(32)
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "60"

from app.database import Base, SessionLocal
from app.core.security import bam_mat_khau
from app.main import app as api
from app.models import LoaiSP, NhaCungCap, NhanVien, SanPham, TaiKhoan


def sqlite_thu_nghiem():
    """SQLite trong RAM, mô phỏng các phép xử lý chuỗi của PostgreSQL."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def cau_hinh(db, _):
        db.execute("PRAGMA foreign_keys=ON")
        db.create_function("lower", 1, lambda s: s.lower() if s is not None else None, deterministic=True)
        db.create_function("regexp_replace", 4, lambda s, *_: re.sub(r"\s+", " ", s), deterministic=True)
        db.create_function("regexp", 2, lambda _, s: bool(s.strip()), deterministic=True)

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def doi_toan_tu(conn, cursor, sql, params, context, many):
        return sql.replace(" ~ '[^[:space:]]'", " REGEXP '[^[:space:]]'"), params

    @event.listens_for(engine, "handle_error")
    def ma_loi(context):
        # PostgreSQL trả SQLSTATE; SQLite dùng tên lỗi riêng.
        loi = context.original_exception
        ten = getattr(loi, "sqlite_errorname", "")
        if ten in ("SQLITE_CONSTRAINT_PRIMARYKEY", "SQLITE_CONSTRAINT_UNIQUE"):
            loi.sqlstate = "23505"
        elif ten == "SQLITE_CONSTRAINT_FOREIGNKEY" or str(loi) == "FOREIGN KEY constraint failed":
            loi.sqlstate = "23503"

    return engine


def khoi_tao(engine):
    SessionLocal.configure(bind=engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for ten, vai_tro in [("ADMIN", "ADMIN"), ("STAFF", "STAFF"), ("STAFF2", "STAFF")]:
            nhan_vien = NhanVien(ma_nv="NV" + ten, ho_ten="Nhân viên " + ten)
            tai_khoan = TaiKhoan(
                ma_tk="TK" + ten,
                ten_dang_nhap=ten.lower() + "_demo",
                mat_khau_bam=bam_mat_khau("Demo21@local"),
                vai_tro=vai_tro,
                nhan_vien=nhan_vien,
            )
            db.add(tai_khoan)
        loai = LoaiSP(ma_loai_sp="REF21", ten_loai_sp="Loại có liên kết")
        ncc = NhaCungCap(ma_ncc="REF21", ten_ncc="Nhà cung cấp mẫu", sdt="0901112224")
        db.add(SanPham(ma_sp="SP21", ten_sp="Bàn mẫu", don_gia=50000, loai_sp=loai, nha_cung_cap=ncc))
        db.commit()


if __name__ == "__main__":
    khoi_tao(sqlite_thu_nghiem())
    uvicorn.run(api, host="127.0.0.1", port=8121)
