"""Tiện ích tạo và quản lý CSDL thử nghiệm (SQLite trong RAM và PostgreSQL schema độc lập)."""

from __future__ import annotations

import os
import re
import secrets
import sqlite3
import sys
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

THU_MUC_GOC = Path(__file__).resolve().parents[2]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

# Chỉ sử dụng biến môi trường thử nghiệm trong tiến trình pytest, không kết nối Neon.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET_KEY", secrets.token_hex(32))
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")

from app.core.security import bam_mat_khau
from app.database import Base, SessionLocal
from app.main import app as api
from app.models import LoaiSP, NhaCungCap, NhanVien, SanPham, TaiKhoan

PG_URL_TEST = os.getenv("TEST_PG_URL")
SOCKET_PG = os.getenv("TEST_PG_SOCKET") or os.getenv("TV2_TEST_PG_SOCKET") or PG_URL_TEST


def tao_sqlite_thu_nghiem():
    """Tạo SQLite trong RAM, mô phỏng các hàm xử lý chuỗi và mã lỗi của PostgreSQL."""
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def cau_hinh(db, _):
        db.execute("PRAGMA foreign_keys=ON")
        db.create_function(
            "lower", 1, lambda s: s.lower() if s is not None else None, deterministic=True
        )
        db.create_function(
            "regexp_replace", 4, lambda s, *_: re.sub(r"\s+", " ", s), deterministic=True
        )
        db.create_function("regexp", 2, lambda _, s: bool(s.strip()), deterministic=True)

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def doi_toan_tu(conn, cursor, sql, params, context, many):
        return sql.replace(" ~ '[^[:space:]]'", " REGEXP '[^[:space:]]'"), params

    @event.listens_for(engine, "handle_error")
    def ma_loi(context):
        loi = context.original_exception
        ten = getattr(loi, "sqlite_errorname", "")
        if ten in ("SQLITE_CONSTRAINT_PRIMARYKEY", "SQLITE_CONSTRAINT_UNIQUE"):
            loi.sqlstate = "23505"
        elif ten == "SQLITE_CONSTRAINT_FOREIGNKEY" or str(loi) == "FOREIGN KEY constraint failed":
            loi.sqlstate = "23503"

    return engine


def khoi_tao_du_lieu_co_ban(engine) -> None:
    """Khởi tạo 10 bảng và bộ tài khoản/danh mục cơ bản cho mỗi ca kiểm thử."""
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
        db.add(
            SanPham(
                ma_sp="SP21",
                ten_sp="Bàn mẫu",
                don_gia=50000,
                loai_sp=loai,
                nha_cung_cap=ncc,
            )
        )
        db.commit()


def lay_engine_hien_tai():
    """Lấy SQLAlchemy Engine đang gắn với SessionLocal của bài kiểm thử hiện tại."""
    engine = SessionLocal.kw.get("bind")
    assert engine is not None, "SessionLocal chưa được gắn engine"
    return engine


def tao_url_pg_schema(ten_schema: str) -> str:
    assert SOCKET_PG
    if PG_URL_TEST:
        sep = "&" if "?" in PG_URL_TEST else "?"
        return f"{PG_URL_TEST}{sep}options=-csearch_path%3D{ten_schema}"
    return (
        f"postgresql+psycopg://tv2@/postgres?host={SOCKET_PG}&options=-csearch_path%3D{ten_schema}"
    )


def tao_engine_pg_schema(ten_schema: str):
    assert SOCKET_PG
    if PG_URL_TEST:
        return create_engine(
            PG_URL_TEST,
            connect_args={"options": f"-csearch_path={ten_schema}"},
        )
    return create_engine(
        "postgresql+psycopg://tv2@/postgres",
        connect_args={"host": SOCKET_PG, "options": f"-csearch_path={ten_schema}"},
    )


def tao_admin_engine_pg():
    assert SOCKET_PG
    if PG_URL_TEST:
        return create_engine(PG_URL_TEST)
    return create_engine(
        "postgresql+psycopg://tv2@/postgres",
        connect_args={"host": SOCKET_PG},
    )


def lay_check_constraints_pg(engine, ten_bang: str = "lich_su_kho") -> dict[str, str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT c.conname, pg_get_constraintdef(c.oid)
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE n.nspname = current_schema()
                  AND t.relname = :ten_bang
                  AND c.contype = 'c'
                ORDER BY c.conname
                """
            ),
            {"ten_bang": ten_bang},
        ).fetchall()
    return {ten: dinh_nghia for ten, dinh_nghia in rows}


def tao_8_bang_goc_pg(engine) -> None:
    """Tạo đúng 8 bảng gốc (trước khi thêm lo_import và lich_su_kho)."""
    import app.models  # noqa: F401

    ds_8_bang = [
        bang
        for ten, bang in Base.metadata.tables.items()
        if ten not in ("lo_import", "lich_su_kho")
    ]
    Base.metadata.create_all(bind=engine, tables=ds_8_bang, checkfirst=True)


def tao_10_bang_cu_thieu_nguon_ton_dau_pg(engine) -> None:
    """Tạo 8 bảng gốc + lo_import + lich_su_kho phiên bản cũ (chưa có cột nguon_ton_dau)."""
    tao_8_bang_goc_pg(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE lo_import (
                    ma_lo VARCHAR(40) PRIMARY KEY,
                    loai_import VARCHAR(30) NOT NULL,
                    ten_file VARCHAR(255) NOT NULL,
                    ma_bam_file VARCHAR(64) NOT NULL,
                    trang_thai VARCHAR(20) NOT NULL,
                    ma_nv VARCHAR(20) NOT NULL REFERENCES nhan_vien(ma_nv) ON DELETE RESTRICT,
                    ngay_tao TIMESTAMPTZ DEFAULT now() NOT NULL,
                    ngay_xac_nhan TIMESTAMPTZ,
                    tong_so_dong INTEGER NOT NULL,
                    so_dong_hop_le INTEGER NOT NULL,
                    so_dong_loi INTEGER NOT NULL,
                    du_lieu_xem_truoc_json TEXT,
                    danh_sach_loi_json TEXT,
                    ket_qua_thuc_thi_json TEXT
                );
                CREATE TABLE lich_su_kho (
                    ma_lich_su BIGSERIAL PRIMARY KEY,
                    ma_sp VARCHAR(20) NOT NULL REFERENCES san_pham(ma_sp) ON DELETE RESTRICT,
                    thoi_gian TIMESTAMPTZ DEFAULT now() NOT NULL,
                    ma_nv VARCHAR(20) REFERENCES nhan_vien(ma_nv) ON DELETE RESTRICT,
                    loai_giao_dich VARCHAR(30) NOT NULL,
                    so_luong_thay_doi INTEGER NOT NULL,
                    ton_truoc INTEGER NOT NULL,
                    ton_sau INTEGER NOT NULL,
                    ma_dh VARCHAR(20) REFERENCES don_hang(ma_dh) ON DELETE RESTRICT,
                    ma_lo VARCHAR(40) REFERENCES lo_import(ma_lo) ON DELETE RESTRICT,
                    ghi_chu VARCHAR(255),
                    CONSTRAINT chk_lich_su_kho_loai CHECK (
                        loai_giao_dich IN ('TON_DAU', 'NHAP_THU_CONG', 'NHAP_EXCEL', 'BAN_HANG', 'HOAN_HUY_DON', 'DIEU_CHINH')
                    ),
                    CONSTRAINT chk_lich_su_kho_ton_truoc CHECK (ton_truoc >= 0),
                    CONSTRAINT chk_lich_su_kho_ton_sau CHECK (ton_sau >= 0),
                    CONSTRAINT chk_lich_su_kho_can_doi CHECK (ton_sau = ton_truoc + so_luong_thay_doi),
                    CONSTRAINT chk_lich_su_kho_dau_so_luong CHECK (
                        (loai_giao_dich = 'TON_DAU' AND so_luong_thay_doi >= 0) OR
                        (loai_giao_dich IN ('NHAP_THU_CONG', 'NHAP_EXCEL', 'HOAN_HUY_DON') AND so_luong_thay_doi > 0) OR
                        (loai_giao_dich = 'BAN_HANG' AND so_luong_thay_doi < 0) OR
                        (loai_giao_dich = 'DIEU_CHINH' AND so_luong_thay_doi <> 0)
                    )
                );
                """
            )
        )


def tao_bang_co_constraint_tuy_chinh_pg(
    engine,
    bieu_thuc_check: str,
    not_valid: bool = False,
) -> str:
    """Tạo 10 bảng cũ + cột nguon_ton_dau + constraint chk_lich_su_kho_nguon_ton_dau tùy chỉnh."""
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(engine)
    hau_to = " NOT VALID" if not_valid else ""
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE lich_su_kho ADD COLUMN nguon_ton_dau VARCHAR(20)"))
        conn.execute(
            text(
                f"ALTER TABLE lich_su_kho "
                f"ADD CONSTRAINT chk_lich_su_kho_nguon_ton_dau "
                f"CHECK ({bieu_thuc_check}){hau_to}"
            )
        )
    return lay_check_constraints_pg(engine)["chk_lich_su_kho_nguon_ton_dau"]


def tao_sqlite_gia_8_bang(db_file: Path) -> str:
    """Tạo file SQLite mô phỏng CSDL 8 bảng cũ có sẵn sản phẩm để kiểm thử migration."""
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE nhan_vien (ma_nv VARCHAR(20) PRIMARY KEY, ho_ten VARCHAR(100) NOT NULL);
        CREATE TABLE loai_sp (ma_loai_sp VARCHAR(20) PRIMARY KEY, ten_loai_sp VARCHAR(100) NOT NULL);
        CREATE TABLE nha_cung_cap (ma_ncc VARCHAR(20) PRIMARY KEY, ten_ncc VARCHAR(150) NOT NULL);
        CREATE TABLE san_pham (
            ma_sp VARCHAR(20) PRIMARY KEY, ten_sp VARCHAR(255) NOT NULL,
            ma_loai_sp VARCHAR(20) NOT NULL, ma_ncc VARCHAR(20) NOT NULL,
            don_gia NUMERIC(18, 2) NOT NULL, ton_kho INTEGER NOT NULL,
            dang_kinh_doanh BOOLEAN NOT NULL
        );
        CREATE TABLE don_hang (ma_dh VARCHAR(20) PRIMARY KEY);
        INSERT INTO loai_sp VALUES ('LSP01', 'Loại 1');
        INSERT INTO nha_cung_cap VALUES ('NCC01', 'NCC 1');
        INSERT INTO san_pham VALUES ('SP-MIG-1', 'SP Cũ', 'LSP01', 'NCC01', 100000, 9, 1);
        """
    )
    conn.commit()
    conn.close()
    return f"sqlite:///{db_file}"
