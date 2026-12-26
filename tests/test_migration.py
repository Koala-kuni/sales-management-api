"""Kiểm thử nâng cấp CSDL (migration), CHECK constraint PostgreSQL, --print-sql, .env và chuỗi khởi tạo CLI."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import Base
from scripts import migrate
from tests.helpers.database import (
    THU_MUC_GOC,
    lay_check_constraints_pg,
    tao_8_bang_goc_pg,
    tao_10_bang_cu_thieu_nguon_ton_dau_pg,
    tao_bang_co_constraint_tuy_chinh_pg,
    tao_sqlite_gia_8_bang,
)
from tests.helpers.sample_data import nap_sp_mau_pg


def _chay_migration_cli(db_url: str, *extra_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "scripts.migrate", "--database-url", db_url, *extra_args],
        cwd=str(THU_MUC_GOC),
        capture_output=True,
        text=True,
    )


def test_migration_sqlite_khong_mat_du_lieu_va_idempotent(tmp_path: Path):
    """Nâng cấp 8 bảng -> 10 bảng trên SQLite giữ nguyên dữ liệu cũ và khởi tạo tồn đầu idempotent."""
    db_file = tmp_path / "test_migration.db"
    db_url = tao_sqlite_gia_8_bang(db_file)

    p1 = _chay_migration_cli(db_url, "--init-opening-stock")
    assert p1.returncode == 0, p1.stderr
    assert "mới ghi 1 sản phẩm" in p1.stdout

    p2 = _chay_migration_cli(db_url, "--init-opening-stock")
    assert p2.returncode == 0, p2.stderr
    assert "mới ghi 0 sản phẩm" in p2.stdout and "bỏ qua 1 sản phẩm" in p2.stdout

    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT ton_kho FROM san_pham WHERE ma_sp='SP-MIG-1'").fetchone() == (9,)
    cot_lo = [row[1] for row in conn.execute("PRAGMA table_info(lo_import)").fetchall()]
    assert "ma_phien_preview" in cot_lo
    rows = conn.execute(
        "SELECT loai_giao_dich, ton_truoc, so_luong_thay_doi, ton_sau FROM lich_su_kho WHERE ma_sp='SP-MIG-1'"
    ).fetchall()
    conn.close()
    assert rows == [("TON_DAU", 0, 9, 9)]


def test_migration_bo_sung_cot_ma_phien_preview_khong_mat_du_lieu(tmp_path: Path):
    """Nâng cấp bảng lo_import cũ bổ sung cột ma_phien_preview an toàn và giữ nguyên lô cũ."""
    db_file = tmp_path / "test_upgrade_col.db"
    db_url = f"sqlite:///{db_file}"

    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE nhan_vien (ma_nv VARCHAR(20) PRIMARY KEY);
        CREATE TABLE san_pham (ma_sp VARCHAR(20) PRIMARY KEY, ton_kho INTEGER NOT NULL);
        CREATE TABLE don_hang (ma_dh VARCHAR(20) PRIMARY KEY);
        CREATE TABLE lo_import (
            ma_lo VARCHAR(40) PRIMARY KEY,
            loai_import VARCHAR(30) NOT NULL,
            ten_file VARCHAR(255) NOT NULL,
            ma_bam_file VARCHAR(64) NOT NULL,
            trang_thai VARCHAR(20) NOT NULL,
            ma_nv VARCHAR(20) NOT NULL,
            ngay_tao DATETIME NOT NULL,
            ngay_xac_nhan DATETIME,
            tong_so_dong INTEGER NOT NULL,
            so_dong_hop_le INTEGER NOT NULL,
            so_dong_loi INTEGER NOT NULL,
            du_lieu_xem_truoc_json TEXT,
            danh_sach_loi_json TEXT,
            ket_qua_thuc_thi_json TEXT
        );
        INSERT INTO nhan_vien VALUES ('NV001');
        INSERT INTO lo_import VALUES (
            'LO-OLD', 'NHAP_THEM_HANG', 'old.xlsx', 'abc', 'CONFIRMED', 'NV001',
            '2026-12-01 00:00:00', '2026-12-01 00:01:00', 1, 1, 0, '[]', '[]', '[]'
        );
        """
    )
    conn.commit()
    conn.close()

    for _ in range(2):
        r = _chay_migration_cli(db_url)
        assert r.returncode == 0, r.stderr

    conn = sqlite3.connect(db_file)
    assert "ma_phien_preview" in [row[1] for row in conn.execute("PRAGMA table_info(lo_import)").fetchall()]
    assert conn.execute("SELECT ma_lo, ma_phien_preview FROM lo_import").fetchall() == [("LO-OLD", None)]
    conn.close()


def test_thu_tu_uu_tien_env_va_chay_lap_migration(tmp_path: Path):
    """Kiểm tra thứ tự ưu tiên --database-url > ENV > .env, không lộ mật khẩu và chạy độc lập với cwd."""
    url_dotenv = tao_sqlite_gia_8_bang(tmp_path / "from_dotenv.db")
    url_os = tao_sqlite_gia_8_bang(tmp_path / "from_os_env.db")
    db_cli = tmp_path / "from_cli.db"
    url_cli = tao_sqlite_gia_8_bang(db_cli)

    fake_root = tmp_path / "fake_proj"
    fake_root.mkdir()
    (fake_root / ".env").write_text(f"DATABASE_URL={url_dotenv}\n", encoding="utf-8")

    assert migrate.xac_dinh_database_url(None, env_map={}, thu_muc_goc=fake_root) == url_dotenv
    assert migrate.xac_dinh_database_url(None, env_map={"DATABASE_URL": url_os}, thu_muc_goc=tmp_path) == url_os
    assert migrate.xac_dinh_database_url(None, env_map={"DATABASE_URL": url_os}, thu_muc_goc=fake_root) == url_os
    assert migrate.xac_dinh_database_url(url_cli, env_map={"DATABASE_URL": url_os}, thu_muc_goc=fake_root) == url_cli
    assert migrate.xac_dinh_database_url(None, env_map={}, thu_muc_goc=tmp_path) is None

    script_path = THU_MUC_GOC / "scripts" / "migrate.py"
    p_sql = subprocess.run(
        [sys.executable, str(script_path), "--print-sql"],
        cwd=str(tmp_path),
        env={"PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        check=True,
    )
    assert "CREATE TABLE IF NOT EXISTS lo_import" in p_sql.stdout
    assert "ma_phien_preview" in p_sql.stdout and "nguon_ton_dau" in p_sql.stdout

    for _ in range(2):
        p_run = subprocess.run(
            [sys.executable, str(script_path), "--database-url", url_cli, "--init-opening-stock"],
            cwd=str(tmp_path),
            capture_output=True,
            text=True,
            check=True,
        )
        assert "password" not in p_run.stdout.lower()

    conn = sqlite3.connect(db_cli)
    assert conn.execute("SELECT ton_kho FROM san_pham WHERE ma_sp='SP-MIG-1'").fetchone() == (9,)
    rows = conn.execute(
        "SELECT loai_giao_dich, nguon_ton_dau, ton_sau FROM lich_su_kho WHERE ma_sp='SP-MIG-1'"
    ).fetchall()
    conn.close()
    assert rows == [("TON_DAU", "HE_THONG", 9)]


def test_print_sql_khong_can_db_va_co_logic_bo_sung_constraint(tmp_path: Path):
    """--print-sql chạy không cần DATABASE_URL và xuất DDL bổ sung CHECK constraint hợp lệ trên PostgreSQL."""
    p = subprocess.run(
        [sys.executable, str(THU_MUC_GOC / "scripts" / "migrate.py"), "--print-sql"],
        cwd=str(tmp_path),
        env={"PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        check=True,
    )
    out = p.stdout
    assert "chk_lich_su_kho_nguon_ton_dau" in out
    assert "ADD CONSTRAINT chk_lich_su_kho_nguon_ton_dau" in out
    assert "ADD CONSTRAINT IF NOT EXISTS" not in out
    assert "pg_constraint" in out


def test_migration_postgresql_8_bang_10_bang_va_check_constraint(pg_schema_factory):
    """Kiểm thử nâng cấp từ 8 bảng, 10 bảng cũ, bảng chỉ thiếu constraint, idempotency và CHECK thực tế trên PG."""
    _, eng_moi, _ = pg_schema_factory("mig_fresh")
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=eng_moi)
    checks_moi = lay_check_constraints_pg(eng_moi)
    cols_moi = {
        c["name"]: (str(c["type"]), bool(c["nullable"]))
        for c in inspect(eng_moi).get_columns("lich_su_kho")
    }
    assert "chk_lich_su_kho_nguon_ton_dau" in checks_moi

    _, eng_8, url_8 = pg_schema_factory("mig_from8")
    tao_8_bang_goc_pg(eng_8)
    assert _chay_migration_cli(url_8).returncode == 0
    assert "chk_lich_su_kho_nguon_ton_dau" in lay_check_constraints_pg(eng_8)

    _, eng_10, url_10 = pg_schema_factory("mig_from10")
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(eng_10)
    assert _chay_migration_cli(url_10).returncode == 0
    assert _chay_migration_cli(url_10).returncode == 0

    cols_10 = {
        c["name"]: (str(c["type"]), bool(c["nullable"]))
        for c in inspect(eng_10).get_columns("lich_su_kho")
    }
    assert cols_10 == cols_moi and lay_check_constraints_pg(eng_10) == checks_moi

    _, eng_col, url_col = pg_schema_factory("mig_colonly")
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(eng_col)
    with eng_col.begin() as conn:
        conn.execute(text("ALTER TABLE lich_su_kho ADD COLUMN nguon_ton_dau VARCHAR(20)"))
    assert "chk_lich_su_kho_nguon_ton_dau" not in lay_check_constraints_pg(eng_col)
    assert _chay_migration_cli(url_col).returncode == 0
    assert lay_check_constraints_pg(eng_col) == checks_moi

    nap_sp_mau_pg(eng_10, "SP-E01-OK", 10)
    with eng_10.begin() as conn:
        for val in ("HE_THONG", "TAO_MOI_SP", "TU_DONG", None):
            conn.execute(
                text(
                    """
                    INSERT INTO lich_su_kho
                    (ma_sp, loai_giao_dich, nguon_ton_dau, so_luong_thay_doi, ton_truoc, ton_sau)
                    VALUES ('SP-E01-OK', 'NHAP_THU_CONG', :val, 1, 10, 11)
                    """
                ),
                {"val": val},
            )

    with pytest.raises(IntegrityError) as exc_info:
        with eng_10.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO lich_su_kho
                    (ma_sp, loai_giao_dich, nguon_ton_dau, so_luong_thay_doi, ton_truoc, ton_sau)
                    VALUES ('SP-E01-OK', 'NHAP_THU_CONG', 'GIA_TRI_SAI', 1, 10, 11)
                    """
                )
            )
    assert "chk_lich_su_kho_nguon_ton_dau" in str(exc_info.value)


def test_migration_du_lieu_cu_null_du_lieu_sai_va_constraint_lech(pg_schema_factory):
    """Bảo toàn TON_DAU nguồn NULL + cảnh báo chính xác; báo lỗi khi có dữ liệu sai hoặc constraint thiếu giá trị."""
    _, eng_null, url_null = pg_schema_factory("mig_null")
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(eng_null)
    nap_sp_mau_pg(eng_null, "SP-OLD-1", 10)
    with eng_null.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO lich_su_kho (ma_sp, loai_giao_dich, so_luong_thay_doi, ton_truoc, ton_sau, ghi_chu)
                VALUES
                    ('SP-OLD-1', 'TON_DAU', 10, 0, 10, 'Tồn đầu cũ chưa gắn nguồn'),
                    ('SP-OLD-1', 'BAN_HANG', -2, 10, 8, 'Bán hàng')
                """
            )
        )
    r7 = _chay_migration_cli(url_null)
    assert r7.returncode == 0, r7.stderr
    assert "TON_DAU" in r7.stdout and "1 bản ghi" in r7.stdout and "1 sản phẩm" in r7.stdout
    with eng_null.connect() as conn:
        assert (
            conn.execute(
                text("SELECT nguon_ton_dau FROM lich_su_kho WHERE ma_sp='SP-OLD-1' AND loai_giao_dich='TON_DAU'")
            ).scalar_one()
            is None
        )

    _, eng_bad, url_bad = pg_schema_factory("mig_bad")
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(eng_bad)
    nap_sp_mau_pg(eng_bad, "SP-BAD-1", 5)
    with eng_bad.begin() as conn:
        conn.execute(text("ALTER TABLE lich_su_kho ADD COLUMN nguon_ton_dau VARCHAR(20)"))
        conn.execute(
            text(
                """
                INSERT INTO lich_su_kho (ma_sp, loai_giao_dich, nguon_ton_dau, so_luong_thay_doi, ton_truoc, ton_sau)
                VALUES ('SP-BAD-1', 'TON_DAU', 'KHONG_HOP_LE', 5, 0, 5)
                """
            )
        )
    r8 = _chay_migration_cli(url_bad)
    assert r8.returncode != 0 and "KHONG_HOP_LE" in (r8.stdout + r8.stderr)
    with eng_bad.connect() as conn:
        assert conn.execute(text("SELECT nguon_ton_dau FROM lich_su_kho WHERE ma_sp='SP-BAD-1'")).scalar_one() == "KHONG_HOP_LE"

    _, eng_drift, url_drift = pg_schema_factory("mig_drift")
    tao_bang_co_constraint_tuy_chinh_pg(
        eng_drift, "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG')"
    )
    r11 = _chay_migration_cli(url_drift)
    assert r11.returncode != 0 and "chk_lich_su_kho_nguon_ton_dau" in (r11.stdout + r11.stderr)


@pytest.mark.parametrize(
    "nhan,bieu_thuc_sai",
    [
        ("not_in", "nguon_ton_dau IS NULL OR nguon_ton_dau NOT IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"),
        ("khac_all", "nguon_ton_dau IS NULL OR nguon_ton_dau::text <> ALL (ARRAY['HE_THONG', 'TAO_MOI_SP', 'TU_DONG']::text[])"),
        ("or_true", "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG') OR TRUE"),
        ("and_false_ngoai", "(nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')) AND FALSE"),
        ("and_false_trong", "nguon_ton_dau IS NULL OR (nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG') AND FALSE)"),
        ("sai_cot_in", "nguon_ton_dau IS NULL OR ma_sp IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"),
        ("sai_cot_null", "ma_sp IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"),
        ("thieu_gia_tri", "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG')"),
        ("thua_gia_tri", "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG', 'GIA_TRI_SAI')"),
        ("chu_thuong", "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('he_thong', 'tao_moi_sp', 'tu_dong')"),
    ],
)
def test_tu_choi_constraint_sai_dinh_nghia(pg_schema_factory, nhan: str, bieu_thuc_sai: str):
    """Phát hiện mọi constraint sai logic, sai cột, thừa/thiếu giá trị hoặc sai chữ hoa/thường trên PostgreSQL."""
    _, eng, db_url = pg_schema_factory("mig_badc")
    dinh_nghia_truoc = tao_bang_co_constraint_tuy_chinh_pg(eng, bieu_thuc_sai)

    res = _chay_migration_cli(db_url)
    thong_bao = res.stdout + res.stderr
    assert res.returncode != 0, f"{nhan}: phải lỗi, nhận stdout={res.stdout!r}"
    assert "chk_lich_su_kho_nguon_ton_dau" in thong_bao and "lich_su_kho" in thong_bao
    assert "Đã đảm bảo cấu trúc hai bảng bổ sung" not in res.stdout
    assert lay_check_constraints_pg(eng)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_truoc


def test_chap_nhan_constraint_chuan_va_doi_thu_tu_gia_tri(pg_schema_factory):
    """Chấp nhận constraint chuẩn hóa = ANY(...) từ model và các hoán vị thứ tự giá trị/vế OR hợp lệ."""
    _, eng_model, url_model = pg_schema_factory("mig_ok_model")
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=eng_model)
    checks_truoc = lay_check_constraints_pg(eng_model)
    assert "= ANY" in checks_truoc["chk_lich_su_kho_nguon_ton_dau"]
    assert _chay_migration_cli(url_model).returncode == 0
    assert lay_check_constraints_pg(eng_model) == checks_truoc

    for bieu_thuc in (
        "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('TU_DONG', 'HE_THONG', 'TAO_MOI_SP')",
        "nguon_ton_dau IN ('TAO_MOI_SP', 'TU_DONG', 'HE_THONG') OR nguon_ton_dau IS NULL",
    ):
        _, eng_i, url_i = pg_schema_factory("mig_ok_ord")
        dinh_nghia_truoc = tao_bang_co_constraint_tuy_chinh_pg(eng_i, bieu_thuc)
        assert _chay_migration_cli(url_i).returncode == 0
        assert lay_check_constraints_pg(eng_i)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_truoc


def test_phat_hien_constraint_not_valid(pg_schema_factory):
    """Constraint có biểu thức đúng nhưng ở trạng thái NOT VALID (convalidated=false) phải bị từ chối."""
    _, eng, db_url = pg_schema_factory("mig_notval")
    dinh_nghia_truoc = tao_bang_co_constraint_tuy_chinh_pg(
        eng,
        "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')",
        not_valid=True,
    )
    res = _chay_migration_cli(db_url)
    thong_bao = (res.stdout + res.stderr).lower()
    assert res.returncode != 0
    assert "not valid" in thong_bao or "validate" in thong_bao
    assert "đã đảm bảo cấu trúc hai bảng bổ sung" not in res.stdout.lower()
    assert lay_check_constraints_pg(eng)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_truoc


def test_thuc_thi_ddl_tu_print_sql_tren_postgresql(pg_schema_factory, tmp_path: Path):
    """Thực thi trực tiếp DDL từ --print-sql trên PostgreSQL cho đủ 6 kịch bản và kiểm tra rollback."""
    ddl_sql = subprocess.run(
        [sys.executable, str(THU_MUC_GOC / "scripts" / "migrate.py"), "--print-sql"],
        cwd=str(tmp_path),
        env={"PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    def chay_ddl(engine) -> None:
        raw_conn = engine.raw_connection()
        try:
            raw_conn.autocommit = True
            with raw_conn.cursor() as cur:
                cur.execute(ddl_sql)
        finally:
            raw_conn.close()

    _, eng_1, _ = pg_schema_factory("mig_ddl1")
    tao_8_bang_goc_pg(eng_1)
    chay_ddl(eng_1)
    chay_ddl(eng_1)
    assert "chk_lich_su_kho_nguon_ton_dau" in lay_check_constraints_pg(eng_1)

    _, eng_2, _ = pg_schema_factory("mig_ddl2")
    tao_10_bang_cu_thieu_nguon_ton_dau_pg(eng_2)
    chay_ddl(eng_2)
    chay_ddl(eng_2)
    assert "chk_lich_su_kho_nguon_ton_dau" in lay_check_constraints_pg(eng_2)

    _, eng_3, _ = pg_schema_factory("mig_ddl3")
    dinh_nghia_3 = tao_bang_co_constraint_tuy_chinh_pg(
        eng_3, "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('TU_DONG', 'HE_THONG', 'TAO_MOI_SP')"
    )
    chay_ddl(eng_3)
    assert lay_check_constraints_pg(eng_3)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_3

    _, eng_4, _ = pg_schema_factory("mig_ddl4")
    tao_bang_co_constraint_tuy_chinh_pg(
        eng_4, "nguon_ton_dau IS NULL OR nguon_ton_dau NOT IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"
    )
    with pytest.raises(Exception) as exc_4:
        chay_ddl(eng_4)
    assert "chk_lich_su_kho_nguon_ton_dau" in str(exc_4.value)
    assert "ma_phien_preview" not in {c["name"] for c in inspect(eng_4).get_columns("lo_import")}

    _, eng_5, _ = pg_schema_factory("mig_ddl5")
    tao_bang_co_constraint_tuy_chinh_pg(
        eng_5, "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG') OR TRUE"
    )
    with pytest.raises(Exception) as exc_5:
        chay_ddl(eng_5)
    assert "chk_lich_su_kho_nguon_ton_dau" in str(exc_5.value)

    _, eng_6, _ = pg_schema_factory("mig_ddl6")
    tao_bang_co_constraint_tuy_chinh_pg(
        eng_6,
        "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')",
        not_valid=True,
    )
    with pytest.raises(Exception) as exc_6:
        chay_ddl(eng_6)
    assert "not valid" in str(exc_6.value).lower() or "validate" in str(exc_6.value).lower()


def test_bao_toan_du_lieu_khi_migration_tu_choi_constraint_sai(pg_schema_factory):
    """Khi migration thất bại do constraint sai, dữ liệu nghiệp vụ, TON_DAU NULL, constraint và cột cũ giữ nguyên."""
    _, eng, db_url = pg_schema_factory("mig_preserve")
    dinh_nghia_truoc = tao_bang_co_constraint_tuy_chinh_pg(
        eng, "nguon_ton_dau IS NULL OR nguon_ton_dau NOT IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"
    )
    nap_sp_mau_pg(eng, "SP-M1", 10)
    nap_sp_mau_pg(eng, "SP-M2", 25)
    with eng.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO lich_su_kho (ma_sp, loai_giao_dich, nguon_ton_dau, so_luong_thay_doi, ton_truoc, ton_sau, ghi_chu)
                VALUES
                    ('SP-M1', 'TON_DAU', NULL, 10, 0, 10, 'Tồn đầu cũ NULL'),
                    ('SP-M2', 'TON_DAU', NULL, 25, 0, 25, 'Tồn đầu cũ NULL')
                """
            )
        )

    def chup():
        with eng.connect() as conn:
            sp = conn.execute(text("SELECT ma_sp, ton_kho FROM san_pham ORDER BY ma_sp")).fetchall()
            lsk = conn.execute(
                text(
                    "SELECT ma_sp, loai_giao_dich, nguon_ton_dau, so_luong_thay_doi, ton_truoc, ton_sau "
                    "FROM lich_su_kho ORDER BY ma_lich_su"
                )
            ).fetchall()
        return sp, lsk, lay_check_constraints_pg(eng)["chk_lich_su_kho_nguon_ton_dau"]

    truoc = chup()
    assert _chay_migration_cli(db_url).returncode != 0
    sau = chup()
    assert sau == truoc and sau[2] == dinh_nghia_truoc
    assert "ma_phien_preview" not in {c["name"] for c in inspect(eng).get_columns("lo_import")}


def test_pham_vi_schema_khong_lan_sang_schema_khac(pg_schema_factory):
    """Migration chỉ kiểm tra constraint trên current_schema(), không ảnh hưởng schema khác cùng CSDL."""
    _, eng_tot, url_tot = pg_schema_factory("mig_sc_ok")
    _, eng_sai, url_sai = pg_schema_factory("mig_sc_bad")

    dinh_nghia_tot = tao_bang_co_constraint_tuy_chinh_pg(
        eng_tot, "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"
    )
    dinh_nghia_sai = tao_bang_co_constraint_tuy_chinh_pg(
        eng_sai, "nguon_ton_dau IS NULL OR nguon_ton_dau NOT IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"
    )

    assert _chay_migration_cli(url_tot).returncode == 0
    assert lay_check_constraints_pg(eng_tot)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_tot
    assert lay_check_constraints_pg(eng_sai)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_sai

    assert _chay_migration_cli(url_sai).returncode != 0
    assert lay_check_constraints_pg(eng_tot)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_tot
    assert lay_check_constraints_pg(eng_sai)["chk_lich_su_kho_nguon_ton_dau"] == dinh_nghia_sai


def test_tai_lieu_huong_dan_dung_lenh_khoi_tao_chuan():
    """Các tài liệu hiện hành sử dụng đúng python -m app.database, không còn lệnh lỗi python app/database.py."""
    cac_tai_lieu = [
        THU_MUC_GOC / "README.md",
        THU_MUC_GOC / "docs" / "API.md",
        THU_MUC_GOC / "docs" / "TESTING.md",
    ]
    for path in cac_tai_lieu:
        noi_dung = path.read_text(encoding="utf-8")
        assert "python app/database.py" not in noi_dung, f"{path.name} vẫn còn lệnh sai"
    assert "python -m app.database" in (THU_MUC_GOC / "README.md").read_text(encoding="utf-8")


def test_khoi_tao_db_migration_va_demo_postgresql(pg_schema_factory):
    """Chạy chuỗi lệnh CLI python -m app.database (2 lần) -> scripts.migrate -> scripts.seed_demo không cần PYTHONPATH."""
    _, eng, db_url = pg_schema_factory("mig_cli")
    env_sach = {
        "PATH": os.environ.get("PATH", ""),
        "DATABASE_URL": db_url,
        "JWT_SECRET_KEY": "clean_cli_test_secret_key_32chars_1234",
    }

    for _ in range(2):
        p = subprocess.run(
            [sys.executable, "-m", "app.database"],
            cwd=str(THU_MUC_GOC),
            env=env_sach,
            capture_output=True,
            text=True,
        )
        assert p.returncode == 0, p.stderr
        assert "ModuleNotFoundError" not in p.stderr
        assert len(inspect(eng).get_table_names()) == 10

    p_mig = subprocess.run(
        [sys.executable, "-m", "scripts.migrate"],
        cwd=str(THU_MUC_GOC),
        env=env_sach,
        capture_output=True,
        text=True,
    )
    assert p_mig.returncode == 0, p_mig.stderr

    p_demo = subprocess.run(
        [sys.executable, "-m", "scripts.seed_demo"],
        cwd=str(THU_MUC_GOC),
        env=env_sach,
        capture_output=True,
        text=True,
    )
    assert p_demo.returncode == 0, p_demo.stderr

    with eng.connect() as conn:
        sp_rows = dict(conn.execute(text("SELECT ma_sp, ton_kho FROM san_pham ORDER BY ma_sp")).fetchall())
        ton_dau = dict(
            conn.execute(
                text("SELECT ma_sp, ton_sau FROM lich_su_kho WHERE loai_giao_dich = 'TON_DAU' ORDER BY ma_sp")
            ).fetchall()
        )
    assert sp_rows == {"OFF-BI-10003350": 10, "TEC-AC-10003063": 12}
    assert ton_dau == {"OFF-BI-10003350": 10, "TEC-AC-10003063": 12}
