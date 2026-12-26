"""Script cập nhật cấu trúc CSDL (không mất dữ liệu cũ) và khởi tạo tồn đầu idempotent.

Thứ tự ưu tiên xác định DATABASE_URL:
1. Tham số dòng lệnh --database-url
2. Biến môi trường DATABASE_URL
3. Biến DATABASE_URL trong file .env nằm ngay tại thư mục gốc của dự án (không duyệt thư mục cha).

Cách dùng:
- In câu lệnh DDL PostgreSQL để rà soát trước (không kết nối CSDL):
    python -m scripts.migrate --print-sql
- Cập nhật cấu trúc bảng/cột/constraint mới và khởi tạo tồn đầu:
    python -m scripts.migrate --init-opening-stock
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateIndex, CreateTable

THU_MUC_GOC = Path(__file__).resolve().parents[1]
if str(THU_MUC_GOC) not in sys.path:
    sys.path.insert(0, str(THU_MUC_GOC))

TEN_CONSTRAINT_NGUON_TON_DAU = "chk_lich_su_kho_nguon_ton_dau"
GIA_TRI_NGUON_TON_DAU_HOP_LE = ("HE_THONG", "TAO_MOI_SP", "TU_DONG")
BIEU_THUC_CHECK_NGUON_TON_DAU = (
    "nguon_ton_dau IS NULL OR nguon_ton_dau IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')"
)


def xac_dinh_database_url(
    cli_url: str | None = None,
    env_map: Mapping[str, str] | None = None,
    thu_muc_goc: Path = THU_MUC_GOC,
) -> str | None:
    """Xác định DATABASE_URL theo thứ tự ưu tiên: --database-url > ENV > .env tại thư mục gốc dự án."""
    if cli_url and cli_url.strip():
        return cli_url.strip()

    nguon_env = os.environ if env_map is None else env_map
    tu_bien_mt = nguon_env.get("DATABASE_URL")
    if tu_bien_mt and tu_bien_mt.strip():
        return tu_bien_mt.strip()

    duong_dan_env = thu_muc_goc / ".env"
    if duong_dan_env.is_file():
        du_lieu_env = dotenv_values(duong_dan_env)
        tu_file_env = du_lieu_env.get("DATABASE_URL")
        if tu_file_env and tu_file_env.strip():
            return tu_file_env.strip()

    return None


_BIEU_THUC_EP_KIEU_CHUOI_PG = (
    r"(?:::\s*(?:character\s+varying(?:\s*\(\s*\d+\s*\))?|varchar(?:\s*\(\s*\d+\s*\))?|text))"
)
_BIEU_THUC_EP_KIEU_MANG_PG = (
    r"(?:::\s*(?:character\s+varying(?:\s*\(\s*\d+\s*\))?|varchar(?:\s*\(\s*\d+\s*\))?|text)\[\])"
)
_BIEU_THUC_COT_NGUON_TON_DAU = (
    rf"(?:\(\s*\"?nguon_ton_dau\"?\s*\)|\"?nguon_ton_dau\"?)\s*{_BIEU_THUC_EP_KIEU_CHUOI_PG}?"
)
_RE_IS_NULL_NGUON_TON_DAU = re.compile(
    r"^\s*\(?\s*\"?nguon_ton_dau\"?\s*\)?\s+[Ii][Ss]\s+[Nn][Uu][Ll][Ll]\s*$"
)
_RE_HANG_CHUOI_PG = re.compile(
    rf"^\s*'((?:''|[^'])*)'\s*{_BIEU_THUC_EP_KIEU_CHUOI_PG}?\s*$"
)
_RE_BANG_HANG_CHUOI = re.compile(
    rf"^\s*{_BIEU_THUC_COT_NGUON_TON_DAU}\s*=\s*'((?:''|[^'])*)'\s*{_BIEU_THUC_EP_KIEU_CHUOI_PG}?\s*$"
)
_RE_ANY_MANG = re.compile(
    rf"^\s*{_BIEU_THUC_COT_NGUON_TON_DAU}\s*=\s*[Aa][Nn][Yy]\s*\((.*)\)\s*$",
    re.DOTALL,
)
_RE_IN_DANH_SACH = re.compile(
    rf"^\s*{_BIEU_THUC_COT_NGUON_TON_DAU}\s+[Ii][Nn]\s*\((.*)\)\s*$",
    re.DOTALL,
)
_RE_ARRAY_NOI_DUNG = re.compile(
    rf"^\s*[Aa][Rr][Rr][Aa][Yy]\s*\[(.*)\]\s*{_BIEU_THUC_EP_KIEU_MANG_PG}?\s*$",
    re.DOTALL,
)


def _ngoac_bao_ngoai_khop_toan_chuoi(chuoi: str) -> bool:
    """Kiểm tra dấu '(' ở đầu chuỗi có khớp đúng với dấu ')' ở cuối chuỗi hay không."""
    if len(chuoi) < 2 or chuoi[0] != "(" or chuoi[-1] != ")":
        return False
    do_sau = 0
    trong_nhay = False
    i = 0
    n = len(chuoi)
    while i < n:
        ky_tu = chuoi[i]
        if trong_nhay:
            if ky_tu == "'":
                if i + 1 < n and chuoi[i + 1] == "'":
                    i += 2
                    continue
                trong_nhay = False
        else:
            if ky_tu == "'":
                trong_nhay = True
            elif ky_tu == "(":
                do_sau += 1
            elif ky_tu == ")":
                do_sau -= 1
                if do_sau == 0 and i < n - 1:
                    return False
                if do_sau < 0:
                    return False
        i += 1
    return not trong_nhay and do_sau == 0


def _bo_ngoac_bao_ngoai(bieu_thuc: str) -> str:
    """Loại bỏ các cặp ngoặc tròn dư bao bọc toàn bộ biểu thức mà không làm thay đổi cấu trúc."""
    ket_qua = bieu_thuc.strip()
    while _ngoac_bao_ngoai_khop_toan_chuoi(ket_qua):
        ket_qua = ket_qua[1:-1].strip()
    return ket_qua


def _tach_cac_ve_or_muc_cao(bieu_thuc: str) -> list[str]:
    """Tách biểu thức theo toán tử OR ở mức ngoặc 0 (ngoài chuỗi nháy đơn)."""
    cac_ve: list[str] = []
    bat_dau = 0
    do_sau_tron = 0
    do_sau_vuong = 0
    trong_nhay = False
    i = 0
    n = len(bieu_thuc)

    while i < n:
        ky_tu = bieu_thuc[i]
        if trong_nhay:
            if ky_tu == "'":
                if i + 1 < n and bieu_thuc[i + 1] == "'":
                    i += 2
                    continue
                trong_nhay = False
            i += 1
            continue

        if ky_tu == "'":
            trong_nhay = True
            i += 1
            continue
        if ky_tu == "(":
            do_sau_tron += 1
        elif ky_tu == ")":
            do_sau_tron -= 1
        elif ky_tu == "[":
            do_sau_vuong += 1
        elif ky_tu == "]":
            do_sau_vuong -= 1
        elif (
            do_sau_tron == 0
            and do_sau_vuong == 0
            and bieu_thuc[i : i + 2].upper() == "OR"
        ):
            truoc_ok = i > 0 and (bieu_thuc[i - 1].isspace() or bieu_thuc[i - 1] == ")")
            sau_ok = i + 2 < n and (bieu_thuc[i + 2].isspace() or bieu_thuc[i + 2] == "(")
            if truoc_ok and sau_ok:
                cac_ve.append(bieu_thuc[bat_dau:i].strip())
                bat_dau = i + 2
                i += 2
                continue
        i += 1

    cac_ve.append(bieu_thuc[bat_dau:].strip())
    return cac_ve


def _tach_phan_tu_danh_sach_hang(noi_dung: str) -> list[str] | None:
    """Tách danh sách phần tử ngăn cách bằng dấu phẩy ở ngoài chuỗi nháy đơn."""
    phan_tu: list[str] = []
    bat_dau = 0
    trong_nhay = False
    do_sau = 0
    i = 0
    n = len(noi_dung)
    while i < n:
        ky_tu = noi_dung[i]
        if trong_nhay:
            if ky_tu == "'":
                if i + 1 < n and noi_dung[i + 1] == "'":
                    i += 2
                    continue
                trong_nhay = False
            i += 1
            continue
        if ky_tu == "'":
            trong_nhay = True
        elif ky_tu in "([":
            do_sau += 1
        elif ky_tu in ")]":
            do_sau -= 1
            if do_sau < 0:
                return None
        elif ky_tu == "," and do_sau == 0:
            phan_tu.append(noi_dung[bat_dau:i].strip())
            bat_dau = i + 1
        i += 1
    if trong_nhay or do_sau != 0:
        return None
    phan_tu.append(noi_dung[bat_dau:].strip())
    return phan_tu


def _trich_xuat_tap_gia_tri_in_hoac_any(ve: str) -> set[str] | None:
    """Xác minh vế `nguon_ton_dau = ANY (ARRAY[...])` hoặc `nguon_ton_dau IN (...)` và trả về tập giá trị giữ nguyên hoa/thường."""
    ve_sach = _bo_ngoac_bao_ngoai(ve)
    khop_any = _RE_ANY_MANG.match(ve_sach)
    if khop_any:
        phan_mang = _bo_ngoac_bao_ngoai(khop_any.group(1))
        # Loại bỏ hậu tố ép kiểu mảng ::text[] / ::character varying[] ngoài ngoặc (nếu có)
        phan_mang = re.sub(rf"\s*{_BIEU_THUC_EP_KIEU_MANG_PG}\s*$", "", phan_mang).strip()
        phan_mang = _bo_ngoac_bao_ngoai(phan_mang)
        khop_arr = _RE_ARRAY_NOI_DUNG.match(phan_mang)
        if not khop_arr:
            return None
        noi_dung_ds = khop_arr.group(1)
    else:
        khop_in = _RE_IN_DANH_SACH.match(ve_sach)
        if not khop_in:
            return None
        noi_dung_ds = khop_in.group(1)

    cac_muc = _tach_phan_tu_danh_sach_hang(noi_dung_ds)
    if not cac_muc:
        return None

    tap_gia_tri: set[str] = set()
    for muc in cac_muc:
        khop_hang = _RE_HANG_CHUOI_PG.match(muc)
        if not khop_hang:
            return None
        tap_gia_tri.add(khop_hang.group(1).replace("''", "'"))
    return tap_gia_tri


def _kiem_tra_dinh_nghia_constraint_nguon_ton_dau(dinh_nghia: str) -> bool:
    """Xác minh chặt cấu trúc và tập giá trị (phân biệt hoa/thường) của chk_lich_su_kho_nguon_ton_dau."""
    if not dinh_nghia:
        return False
    chuan = dinh_nghia.strip()
    if not chuan[:5].upper() == "CHECK":
        return False
    phan_sau_check = chuan[5:].strip()
    if not _ngoac_bao_ngoai_khop_toan_chuoi(phan_sau_check):
        return False

    than = _bo_ngoac_bao_ngoai(phan_sau_check)
    cac_ve = _tach_cac_ve_or_muc_cao(than)
    tap_chuan = set(GIA_TRI_NGUON_TON_DAU_HOP_LE)

    # Dạng 1 (chuẩn PostgreSQL): (nguon_ton_dau IS NULL) OR (nguon_ton_dau = ANY (ARRAY[...])) (cho phép đảo 2 vế OR)
    if len(cac_ve) == 2:
        ve_0 = _bo_ngoac_bao_ngoai(cac_ve[0])
        ve_1 = _bo_ngoac_bao_ngoai(cac_ve[1])
        if _RE_IS_NULL_NGUON_TON_DAU.match(ve_0):
            return _trich_xuat_tap_gia_tri_in_hoac_any(ve_1) == tap_chuan
        if _RE_IS_NULL_NGUON_TON_DAU.match(ve_1):
            return _trich_xuat_tap_gia_tri_in_hoac_any(ve_0) == tap_chuan
        return False

    # Dạng 2 (tương đương tường minh): nguon_ton_dau IS NULL OR nguon_ton_dau = 'HE_THONG' OR ...
    if len(cac_ve) >= 4:
        so_ve_null = 0
        tap_so_sanh: set[str] = set()
        for ve in cac_ve:
            ve_sach = _bo_ngoac_bao_ngoai(ve)
            if _RE_IS_NULL_NGUON_TON_DAU.match(ve_sach):
                so_ve_null += 1
                continue
            khop_eq = _RE_BANG_HANG_CHUOI.match(ve_sach)
            if not khop_eq:
                return False
            tap_so_sanh.add(khop_eq.group(1).replace("''", "'"))
        return so_ve_null == 1 and tap_so_sanh == tap_chuan

    return False


def in_ddl_postgresql() -> None:
    """Biên dịch và in câu lệnh SQL tạo bảng/cột/constraint mới cho PostgreSQL để kiểm tra trước."""
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    os.environ.setdefault("JWT_SECRET_KEY", "preview-ddl-only-key")

    from app.models.lich_su_kho import LichSuKho
    from app.models.lo_import import LoImport

    pg = postgresql.dialect()
    print("-- DDL bổ sung cho 3 chức năng mới (không làm thay đổi hay xóa 8 bảng hiện có)")
    print("BEGIN;")
    for model in (LoImport, LichSuKho):
        table = model.__table__
        ddl_bang = str(CreateTable(table, if_not_exists=True).compile(dialect=pg)).strip()
        print(f"\n{ddl_bang};")
        for idx in sorted(table.indexes, key=lambda i: i.name or ""):
            ddl_idx = str(CreateIndex(idx, if_not_exists=True).compile(dialect=pg)).strip()
            print(f"{ddl_idx};")

    print(
        "\n-- Nâng cấp cột và kiểm tra/bổ sung CHECK constraint cho CSDL đã có bảng lo_import / lich_su_kho (idempotent)"
    )
    print("ALTER TABLE lo_import ADD COLUMN IF NOT EXISTS ma_phien_preview VARCHAR(36);")
    print("ALTER TABLE lich_su_kho ADD COLUMN IF NOT EXISTS nguon_ton_dau VARCHAR(20);")
    print(
        f"""DO $$
DECLARE
    v_contype CHAR(1);
    v_convalidated BOOLEAN;
    v_dinh_nghia TEXT;
    v_chuan TEXT;
    v_cac_gia_tri TEXT[];
    v_hop_le BOOLEAN := FALSE;
    v_cot TEXT := '(?:\\(\\s*nguon_ton_dau\\s*\\)|nguon_ton_dau)(?:::(?:character varying(?:\\(\\d+\\))?|varchar(?:\\(\\d+\\))?|text))?';
    v_is_null TEXT := '\\(?\\s*nguon_ton_dau\\s+IS\\s+NULL\\s*\\)?';
    v_item TEXT := '''(?:HE_THONG|TAO_MOI_SP|TU_DONG)''(?:::(?:character varying(?:\\(\\d+\\))?|varchar(?:\\(\\d+\\))?|text))?';
    v_any TEXT;
BEGIN
    SELECT c.contype, c.convalidated, pg_get_constraintdef(c.oid)
    INTO v_contype, v_convalidated, v_dinh_nghia
    FROM pg_constraint c
    JOIN pg_class t ON t.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = t.relnamespace
    WHERE n.nspname = current_schema()
      AND t.relname = 'lich_su_kho'
      AND c.conname = '{TEN_CONSTRAINT_NGUON_TON_DAU}';

    IF NOT FOUND THEN
        ALTER TABLE lich_su_kho
        ADD CONSTRAINT {TEN_CONSTRAINT_NGUON_TON_DAU}
        CHECK ({BIEU_THUC_CHECK_NGUON_TON_DAU});
        RETURN;
    END IF;

    IF v_contype <> 'c' THEN
        RAISE EXCEPTION 'Constraint {TEN_CONSTRAINT_NGUON_TON_DAU} trên bảng lich_su_kho không phải loại CHECK (contype=%). Vui lòng kiểm tra thủ công.', v_contype;
    END IF;

    IF NOT v_convalidated THEN
        RAISE EXCEPTION 'Constraint {TEN_CONSTRAINT_NGUON_TON_DAU} trên bảng lich_su_kho đang ở trạng thái NOT VALID (chưa được validate): %. Vui lòng kiểm tra dữ liệu và chạy VALIDATE CONSTRAINT thủ công.', v_dinh_nghia;
    END IF;

    v_chuan := regexp_replace(btrim(v_dinh_nghia), '\\s+', ' ', 'g');
    v_any := '\\(?\\s*' || v_cot || '\\s*=\\s*ANY\\s*\\(\\s*\\(*\\s*ARRAY\\s*\\[\\s*'
             || v_item || '\\s*,\\s*' || v_item || '\\s*,\\s*' || v_item
             || '\\s*\\]\\s*\\)*(?:::(?:character varying(?:\\(\\d+\\))?|varchar(?:\\(\\d+\\))?|text)\\[\\])?\\s*\\)*\\s*\\)\\s*\\)?';

    IF v_chuan ~ ('^CHECK\\s*\\(\\s*\\(*\\s*' || v_is_null || '\\s+OR\\s+' || v_any || '\\s*\\)*\\s*\\)$')
       OR v_chuan ~ ('^CHECK\\s*\\(\\s*\\(*\\s*' || v_any || '\\s+OR\\s+' || v_is_null || '\\s*\\)*\\s*\\)$')
    THEN
        SELECT array_agg(DISTINCT m[1] ORDER BY m[1])
        INTO v_cac_gia_tri
        FROM regexp_matches(v_chuan, '''([^'']*)''', 'g') AS m;

        IF v_cac_gia_tri = ARRAY['HE_THONG', 'TAO_MOI_SP', 'TU_DONG'] THEN
            v_hop_le := TRUE;
        END IF;
    END IF;

    IF NOT v_hop_le THEN
        RAISE EXCEPTION 'Constraint {TEN_CONSTRAINT_NGUON_TON_DAU} trên bảng lich_su_kho có định nghĩa không khớp quy tắc chuẩn. Thực tế: %. Mong đợi: CHECK (nguon_ton_dau IS NULL OR nguon_ton_dau IN (''HE_THONG'', ''TAO_MOI_SP'', ''TU_DONG'')). Vui lòng kiểm tra thủ công.', v_dinh_nghia;
    END IF;
END $$;
COMMIT;"""
    )


def cap_nhat_csdl(
    database_url: str,
    khoi_tao_ton_dau: bool = False,
    ghi_chu_ton_dau: str | None = None,
) -> None:
    """Tạo bảng/cột/constraint mới nếu chưa có, kiểm tra dữ liệu và rà soát TON_DAU chưa rõ nguồn."""
    os.environ["DATABASE_URL"] = database_url
    os.environ.setdefault("JWT_SECRET_KEY", "migration-script-placeholder-key")

    from app.database import Base
    import app.models  # noqa: F401
    from app.models.lich_su_kho import LichSuKho
    from app.models.lo_import import LoImport
    from app.services.kho import DichVuKho

    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    dialect_name = engine.dialect.name
    try:
        # 1. Tạo 2 bảng mới nếu chưa tồn tại (checkfirst=True), không đụng 8 bảng cũ
        Base.metadata.create_all(
            bind=engine,
            tables=[LoImport.__table__, LichSuKho.__table__],
            checkfirst=True,
        )

        # 2. Thực hiện nâng cấp cột + kiểm tra dữ liệu + bổ sung CHECK constraint trong 1 transaction
        with engine.begin() as ket_noi:
            bo_kiem_tra = inspect(ket_noi)
            cac_bang = set(bo_kiem_tra.get_table_names())
            if "lo_import" not in cac_bang or "lich_su_kho" not in cac_bang:
                raise RuntimeError(
                    "Không tìm thấy bảng lo_import hoặc lich_su_kho sau bước khởi tạo."
                )

            cac_cot_lo_import = {cot["name"] for cot in bo_kiem_tra.get_columns("lo_import")}
            if "ma_phien_preview" not in cac_cot_lo_import:
                ket_noi.execute(
                    text("ALTER TABLE lo_import ADD COLUMN ma_phien_preview VARCHAR(36)")
                )
                print("Đã bổ sung cột mới lo_import.ma_phien_preview (dữ liệu cũ giữ nguyên).")

            cac_cot_lich_su = {cot["name"] for cot in bo_kiem_tra.get_columns("lich_su_kho")}
            if "nguon_ton_dau" not in cac_cot_lich_su:
                ket_noi.execute(
                    text("ALTER TABLE lich_su_kho ADD COLUMN nguon_ton_dau VARCHAR(20)")
                )
                print("Đã bổ sung cột mới lich_su_kho.nguon_ton_dau (dữ liệu cũ giữ nguyên).")

            # Kiểm tra dữ liệu nguồn tồn đầu bất hợp lệ trước khi áp dụng CHECK constraint
            ds_gia_tri_sai = list(
                ket_noi.execute(
                    text(
                        """
                        SELECT nguon_ton_dau, COUNT(*) AS so_dong
                        FROM lich_su_kho
                        WHERE nguon_ton_dau IS NOT NULL
                          AND nguon_ton_dau NOT IN ('HE_THONG', 'TAO_MOI_SP', 'TU_DONG')
                        GROUP BY nguon_ton_dau
                        ORDER BY nguon_ton_dau
                        """
                    )
                ).fetchall()
            )
            if ds_gia_tri_sai:
                chi_tiet = ", ".join(f"'{gt}' ({dem} dòng)" for gt, dem in ds_gia_tri_sai)
                raise ValueError(
                    f"Phát hiện dữ liệu lich_su_kho.nguon_ton_dau không hợp lệ: {chi_tiet}. "
                    "Migration đã dừng và hoàn tác (rollback); hệ thống không tự sửa hay xóa dữ liệu cũ. "
                    "Vui lòng kiểm tra và chuẩn hóa thủ công về một trong các giá trị "
                    "HE_THONG, TAO_MOI_SP, TU_DONG hoặc NULL trước khi chạy lại."
                )

            if dialect_name == "postgresql":
                thong_tin_constraint = ket_noi.execute(
                    text(
                        """
                        SELECT c.contype, c.convalidated, pg_get_constraintdef(c.oid)
                        FROM pg_constraint c
                        JOIN pg_class t ON t.oid = c.conrelid
                        JOIN pg_namespace n ON n.oid = t.relnamespace
                        WHERE n.nspname = current_schema()
                          AND t.relname = 'lich_su_kho'
                          AND c.conname = :ten_constraint
                        """
                    ),
                    {"ten_constraint": TEN_CONSTRAINT_NGUON_TON_DAU},
                ).one_or_none()

                if thong_tin_constraint is None:
                    ket_noi.execute(
                        text(
                            f"ALTER TABLE lich_su_kho "
                            f"ADD CONSTRAINT {TEN_CONSTRAINT_NGUON_TON_DAU} "
                            f"CHECK ({BIEU_THUC_CHECK_NGUON_TON_DAU})"
                        )
                    )
                    print(
                        f"Đã bổ sung CHECK constraint {TEN_CONSTRAINT_NGUON_TON_DAU} trên bảng lich_su_kho."
                    )
                else:
                    loai_constraint, da_xac_thuc, dinh_nghia_hien_co = thong_tin_constraint
                    if loai_constraint != "c":
                        raise ValueError(
                            f"Bảng lich_su_kho đã tồn tại constraint '{TEN_CONSTRAINT_NGUON_TON_DAU}' "
                            f"nhưng không phải loại CHECK (contype='{loai_constraint}'). "
                            f"Định nghĩa mong đợi: CHECK ({BIEU_THUC_CHECK_NGUON_TON_DAU}). "
                            f"Định nghĩa thực tế: {dinh_nghia_hien_co}. "
                            "Hệ thống đã dừng migration và không tự ý xóa/sửa constraint; "
                            "vui lòng kiểm tra thủ công trước khi chạy lại."
                        )
                    if not da_xac_thuc:
                        raise ValueError(
                            f"Constraint '{TEN_CONSTRAINT_NGUON_TON_DAU}' trên bảng lich_su_kho đang ở trạng thái "
                            f"NOT VALID (chưa được validate, convalidated=false). "
                            f"Định nghĩa hiện tại: {dinh_nghia_hien_co}. "
                            f"Định nghĩa mong đợi: CHECK ({BIEU_THUC_CHECK_NGUON_TON_DAU}) ở trạng thái đã validate. "
                            "Hệ thống đã dừng migration để tránh báo schema hoàn chỉnh giả và không tự thay đổi dữ liệu; "
                            "vui lòng kiểm tra dữ liệu lịch sử rồi chạy VALIDATE CONSTRAINT thủ công."
                        )
                    if not _kiem_tra_dinh_nghia_constraint_nguon_ton_dau(dinh_nghia_hien_co):
                        raise ValueError(
                            f"Constraint '{TEN_CONSTRAINT_NGUON_TON_DAU}' trên bảng lich_su_kho "
                            f"có định nghĩa không khớp quy tắc chuẩn. "
                            f"Định nghĩa mong đợi: CHECK ({BIEU_THUC_CHECK_NGUON_TON_DAU}). "
                            f"Định nghĩa thực tế: {dinh_nghia_hien_co}. "
                            "Hệ thống đã dừng migration và không tự ý xóa hay thay thế constraint; "
                            "vui lòng rà soát và xử lý thủ công trước khi chạy lại."
                        )
            else:
                print(
                    "Lưu ý (SQLite): SQLite không hỗ trợ ALTER TABLE ADD CONSTRAINT trên bảng đã tồn tại; "
                    "CHECK constraint chỉ được kiểm chứng đầy đủ trên PostgreSQL."
                )

        print("Đã đảm bảo cấu trúc hai bảng bổ sung: lo_import, lich_su_kho (dữ liệu cũ giữ nguyên).")

        # 3. Khởi tạo tồn đầu nếu có cờ --init-opening-stock
        if khoi_tao_ton_dau:
            with Session() as db:
                ket_qua = DichVuKho(db).khoi_tao_ton_dau_hang_loat(
                    ma_nv=None,
                    ghi_chu=ghi_chu_ton_dau
                    or "Khởi tạo tồn đầu từ SanPham.ton_kho hiện có (không trừ lại đơn lịch sử)",
                )
            print(
                f"Khởi tạo tồn đầu hoàn tất: mới ghi {ket_qua.so_san_pham_da_khoi_tao} sản phẩm, "
                f"bỏ qua {ket_qua.so_san_pham_bo_qua} sản phẩm đã có lịch sử "
                f"(tổng {ket_qua.tong_san_pham} sản phẩm)."
            )
            if ket_qua.canh_bao:
                print(f"Cảnh báo: {ket_qua.canh_bao}")

        # 4. Rà soát các bản ghi TON_DAU cũ có nguon_ton_dau IS NULL (không tính giao dịch khác)
        with engine.connect() as ket_noi:
            so_ban_ghi_null, so_sp_anh_huong = ket_noi.execute(
                text(
                    """
                    SELECT COUNT(*), COUNT(DISTINCT ma_sp)
                    FROM lich_su_kho
                    WHERE loai_giao_dich = 'TON_DAU'
                      AND nguon_ton_dau IS NULL
                    """
                )
            ).one()
        if int(so_ban_ghi_null) > 0:
            print(
                f"Cảnh báo rà soát dữ liệu lịch sử: phát hiện {int(so_ban_ghi_null)} bản ghi TON_DAU "
                f"(thuộc {int(so_sp_anh_huong)} sản phẩm) có nguon_ton_dau = NULL. "
                "Hệ thống giữ nguyên NULL (không tự suy đoán HE_THONG hay TAO_MOI_SP) và xử lý thận trọng "
                "như sản phẩm có sẵn khi lập báo cáo quá khứ (có thể chặn báo cáo trước mốc của bản ghi đó). "
                "Nếu cần phân loại lại, vui lòng đối chiếu chứng từ gốc và cập nhật thủ công có kiểm chứng."
            )
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cập nhật bảng/cột/constraint cho 3 chức năng bổ sung mà không mất dữ liệu hiện có."
    )
    parser.add_argument(
        "--print-sql",
        action="store_true",
        help="Chỉ in câu lệnh DDL PostgreSQL, không kết nối CSDL.",
    )
    parser.add_argument(
        "--database-url",
        type=str,
        default=None,
        help="Chuỗi kết nối CSDL đích (ưu tiên cao nhất, sau đó đến ENV DATABASE_URL và file .env).",
    )
    parser.add_argument(
        "--init-opening-stock",
        action="store_true",
        help="Ghi nhận SanPham.ton_kho hiện tại làm tồn đầu cho sản phẩm chưa có lịch sử (idempotent).",
    )
    parser.add_argument(
        "--ghi-chu",
        type=str,
        default=None,
        help="Ghi chú tùy chỉnh cho các bản ghi tồn đầu khởi tạo.",
    )
    args = parser.parse_args()

    if args.print_sql:
        in_ddl_postgresql()
        return

    db_url = xac_dinh_database_url(cli_url=args.database_url)
    if not db_url:
        raise SystemExit(
            "Lỗi: Không tìm thấy DATABASE_URL từ --database-url, biến môi trường hoặc file .env của dự án."
        )

    try:
        cap_nhat_csdl(
            database_url=db_url,
            khoi_tao_ton_dau=args.init_opening_stock,
            ghi_chu_ton_dau=args.ghi_chu,
        )
    except (ValueError, RuntimeError) as loi:
        raise SystemExit(f"Lỗi migration: {loi}") from loi


if __name__ == "__main__":
    main()
