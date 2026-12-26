"""Kiểm thử toàn diện cho chức năng Import Dataset Superstore (1 cổng 8000, 1 database PostgreSQL Local)."""

from __future__ import annotations

from datetime import date, datetime
import io
from uuid import uuid4

from fastapi.testclient import TestClient
import openpyxl
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.database import SessionLocal
from app.models import (
    ChiTietDonHang,
    DonHang,
    KhachHang,
    LichSuKho,
    LoImport,
    LoaiSP,
    NhaCungCap,
    NhanVien,
    SanPham,
    TaiKhoan,
)
from app.models.lich_su_kho import LoaiGiaoDichKho, NguonTonDau
from app.services import superstore_import as ss_service
from scripts.init_superstore_db import khoi_tao_admin_toi_thieu_superstore
from tests.helpers.auth import dang_nhap
from tests.helpers.database import (
    SOCKET_PG,
    THU_MUC_GOC,
    api,
    tao_engine_pg_schema,
    tao_sqlite_thu_nghiem,
)
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx

DUONG_DAN_SUPERSTORE = THU_MUC_GOC / "data" / "Dataset_Superstore.xlsx"


def _tao_workbook_nhieu_sheet(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    ws_dau = wb.active
    for idx, (ten_sheet, cac_dong) in enumerate(sheets.items()):
        ws = ws_dau if idx == 0 else wb.create_sheet(title=ten_sheet)
        ws.title = ten_sheet
        for dong in cac_dong:
            ws.append(dong)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def tao_mini_superstore_bytes(so_luong_sp1: int = 15) -> bytes:
    """Tạo workbook Superstore thu gọn hợp lệ đủ 6 sheet để test nhanh các luồng nghiệp vụ."""
    return _tao_workbook_nhieu_sheet(
        {
            "Orders": [
                [
                    "Order ID",
                    "Product ID",
                    "Customer ID",
                    "Category",
                    "Quantity",
                    "Sales",
                    "Discount",
                    "City",
                    "State",
                    "Country",
                ],
                [
                    "CA-2014-0001",
                    "SP-MINI-01",
                    "KH-MINI-01",
                    "Technology",
                    2,
                    100.0,
                    0.0,
                    "Seattle",
                    "Washington",
                    "United States",
                ],
                [
                    "CA-2014-0001",
                    "SP-MINI-02",
                    "KH-MINI-01",
                    "Furniture",
                    1,
                    50.0,
                    0.0,
                    "Seattle",
                    "Washington",
                    "United States",
                ],
            ],
            "LoaiSP": [
                ["MaLoaiSP", "TenLoaiSP", "MoTa"],
                ["LSP1", "Công nghệ", "Thiết bị công nghệ"],
                ["LSP2", "Nội thất", "Bàn ghế văn phòng"],
            ],
            "NhanVien": [
                ["MaNV", "Luong"],
                ["EMP001", 25000000],
                ["EMP002", 12000000],
            ],
            "SanPham": [
                ["MaSP", "TenSP", "MaLoaiSP", "TonKho"],
                ["SP-MINI-01", "Chuột không dây Mini", "LSP1", so_luong_sp1],
                ["SP-MINI-02", "Ghế công thái học Mini", "LSP2", 8],
            ],
            "KhachHang": [
                ["MaKH", "TenKH"],
                ["KH-MINI-01", "Nguyễn Minh Khách"],
            ],
            "DonHang": [
                ["MaDH", "NgayDH", "MaKH", "MaNV"],
                ["CA-2014-0001", datetime(2014, 6, 15, 0, 0, 0), "KH-MINI-01", "EMP002"],
            ],
        }
    )


@pytest.fixture
def superstore_client(monkeypatch, tmp_path):
    """Fixture tạo CSDL sạch với đủ 10 bảng + duy nhất 1 Admin tối thiểu (NV001/TK001)."""
    monkeypatch.setattr(ss_service, "_THU_MUC_STAGING_MAC_DINH", tmp_path / "staging")
    monkeypatch.setattr(settings, "SUPERSTORE_DATABASE_NAME", None)

    ten_schema = None
    if SOCKET_PG:
        ten_schema = "test_ss_" + uuid4().hex[:12]
        engine = tao_engine_pg_schema(ten_schema)
        with engine.begin() as conn:
            conn.execute(CreateSchema(ten_schema))
            ten_db = conn.execute(text("SELECT current_database()")).scalar_one()
        monkeypatch.setattr(settings, "SUPERSTORE_DATABASE_NAME", ten_db)
    else:
        engine = tao_sqlite_thu_nghiem()

    try:
        SessionLocal.configure(bind=engine)
        khoi_tao_admin_toi_thieu_superstore(engine)
        with TestClient(api) as test_client:
            yield test_client, engine
    finally:
        if SOCKET_PG and ten_schema:
            with engine.begin() as conn:
                conn.execute(DropSchema(ten_schema, cascade=True))
        engine.dispose()


# =============================================================================
# 1. Khởi tạo DB, Health Check, Phân quyền và Bảo vệ PostgreSQL Local
# =============================================================================


def test_health_check_don_gian_va_dang_nhap_truoc_khi_import(superstore_client):
    """Database mới chỉ có Admin tối thiểu: health trả đúng chuẩn, đăng nhập trước khi import hoạt động."""
    client, _ = superstore_client
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "database": "connected", "result": 1}

    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")
    r_me = client.get("/api/auth/me", headers=admin_hdr)
    assert r_me.status_code == 200
    assert r_me.json()["ten_dang_nhap"] == "admin_01"
    assert client.get("/api/products", headers=admin_hdr).json() == []
    assert client.get("/api/orders", headers=admin_hdr).json() == []


def test_bao_ve_database_chan_ten_db_khong_khop_postgresql(superstore_client, monkeypatch):
    """Trên PostgreSQL, nếu SUPERSTORE_DATABASE_NAME khác current_database() thì phải chặn 403."""
    if not SOCKET_PG:
        pytest.skip("Cần PostgreSQL cục bộ để kiểm thử bảo vệ current_database()")
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")
    monkeypatch.setattr(settings, "SUPERSTORE_DATABASE_NAME", "database_khong_khop_nao_do")

    r_prev = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    )
    assert r_prev.status_code == 403


def test_staff_va_chua_dang_nhap_bi_chan_import_superstore(superstore_client):
    """Chưa đăng nhập nhận 401; Staff nhận 403 trên cả 4 endpoint Import Superstore."""
    client, _ = superstore_client

    assert (
        client.post(
            "/api/imports/superstore/preview",
            files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
        ).status_code
        == 401
    )
    assert client.get("/api/imports").status_code == 401

    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")
    p = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-MINI-AUTH"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    ).json()
    assert (
        client.post(
            "/api/imports/superstore/LO-MINI-AUTH/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
        ).status_code
        == 200
    )

    staff_hdr = dang_nhap(client, "staff_01", "Staff@123")
    assert (
        client.post(
            "/api/imports/superstore/preview",
            headers=staff_hdr,
            files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/imports/superstore/LO-MINI-AUTH/confirm",
            headers=staff_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
        ).status_code
        == 403
    )
    assert client.get("/api/imports", headers=staff_hdr).status_code == 403
    assert client.get("/api/imports/LO-MINI-AUTH", headers=staff_hdr).status_code == 403


# =============================================================================
# 2. Kiểm thử Preview (định dạng, sheet, cột, dữ liệu lỗi, không ghi dữ liệu nghiệp vụ)
# =============================================================================


def test_preview_tu_choi_file_sai_dinh_dang_va_file_hong(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    assert (
        client.post(
            "/api/imports/superstore/preview",
            headers=admin_hdr,
            files={"file": ("data.csv", b"a,b\n1,2\n", "text/csv")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/imports/superstore/preview",
            headers=admin_hdr,
            files={"file": ("corrupt.xlsx", b"not-a-valid-zip", MIME_XLSX)},
        ).status_code
        == 400
    )


def test_preview_bao_loi_thieu_sheet_va_thieu_cot(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    file_thieu_sheet = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP01", 5]])
    r_sheet = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-THIEU-SHEET"},
        files={"file": ("thieu_sheet.xlsx", file_thieu_sheet, MIME_XLSX)},
    )
    assert r_sheet.status_code == 422
    assert r_sheet.json()["trang_thai"] == "INVALID"
    assert r_sheet.json()["tong_so_loi"] == 6

    file_thieu_cot = _tao_workbook_nhieu_sheet(
        {
            "Orders": [["Order ID", "Product ID", "Customer ID", "Category", "Quantity", "Sales", "Discount"]],
            "LoaiSP": [["MaLoaiSP", "TenLoaiSP"], ["LSP1", "Loại 1"]],
            "NhanVien": [["MaNV", "Luong"], ["EMP001", 10000000]],
            "SanPham": [["MaSP", "TenSP", "MaLoaiSP"], ["SP1", "SP 1", "LSP1"]],
            "KhachHang": [["MaKH", "TenKH"], ["KH1", "KH 1"]],
            "DonHang": [["MaDH", "NgayDH", "MaKH", "MaNV"], ["DH1", "2014-01-01", "KH1", "EMP001"]],
        }
    )
    r_cot = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-THIEU-COT"},
        files={"file": ("thieu_cot.xlsx", file_thieu_cot, MIME_XLSX)},
    )
    assert r_cot.status_code == 422
    assert any("TonKho" in loi["nguyen_nhan"] for loi in r_cot.json()["danh_sach_loi"])


def test_preview_bao_loi_du_lieu_va_kieu_ngay_thang_khong_gay_500(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    file_loi = _tao_workbook_nhieu_sheet(
        {
            "Orders": [
                ["Order ID", "Product ID", "Customer ID", "Category", "Quantity", "Sales", "Discount"],
                ["CA-2014-0001", "SP-KHONG-TON-TAI", "KH-MINI-01", "InvalidCat", date(2026, 12, 26), -10.0, 1.5],
            ],
            "LoaiSP": [["MaLoaiSP", "TenLoaiSP"], ["LSP1", "Công nghệ"]],
            "NhanVien": [["MaNV", "Luong"], ["EMP001", 20000000]],
            "SanPham": [["MaSP", "TenSP", "MaLoaiSP", "TonKho"], ["SP-1", "SP 1", "LSP999", datetime(2026, 12, 26)]],
            "KhachHang": [["MaKH", "TenKH"], ["KH-MINI-01", "Khách A"]],
            "DonHang": [["MaDH", "NgayDH", "MaKH", "MaNV"], ["CA-2014-0001", "ngay-sai", "KH-MINI-01", "EMP001"]],
        }
    )
    res = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-DATA-LOI"},
        files={"file": ("loi.xlsx", file_loi, MIME_XLSX)},
    )
    assert res.status_code == 422
    assert res.json()["tong_so_loi"] >= 5
    assert res.json()["co_the_xac_nhan"] is False

    # Truy vấn lại lô INVALID qua GET /api/imports/{ma_lo} trả về đầy đủ LoiSuperstore
    r_ct = client.get("/api/imports/LO-DATA-LOI", headers=admin_hdr)
    assert r_ct.status_code == 200
    assert r_ct.json()["trang_thai"] == "INVALID"
    assert len(r_ct.json()["danh_sach_loi"]) >= 5

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SanPham)) == 0
        assert db.scalar(select(func.count()).select_from(DonHang)) == 0
        assert db.scalar(select(func.count()).select_from(LichSuKho)) == 0


def test_preview_hop_le_khong_ghi_du_lieu_nghiep_vu(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    res = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-MINI-PREV"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    )
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["hop_le"] is True and d["co_the_xac_nhan"] is True
    assert d["thong_ke"]["san_pham"] == 2
    assert d["thong_ke"]["tong_ton_kho"] == 23
    assert d["thong_ke"]["tong_doanh_thu"] == (100 + 50) * 26_000
    assert len(d["du_lieu_mau"]["san_pham"]) == 2

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SanPham)) == 0
        assert db.scalar(select(func.count()).select_from(KhachHang)) == 0
        assert db.scalar(select(func.count()).select_from(DonHang)) == 0
        assert db.scalar(select(func.count()).select_from(LichSuKho)) == 0
        assert db.scalar(select(func.count()).select_from(NhanVien)) == 1


# =============================================================================
# 3. Kiểm thử Confirm, Lịch sử Import, Xung đột DB và Rollback
# =============================================================================


def test_confirm_thanh_cong_sai_phien_chong_trung_va_lich_su_chi_superstore(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    # Giả lập có 1 lô lịch sử cũ thuộc loại NHAP_THEM_HANG trong CSDL để xác minh API chỉ trả SUPERSTORE
    with SessionLocal() as db:
        db.add(
            LoImport(
                ma_lo="LO-LEGACY-OLD",
                loai_import="NHAP_THEM_HANG",
                ten_file="legacy.xlsx",
                ma_bam_file="b" * 64,
                ma_phien_preview=None,
                trang_thai="CONFIRMED",
                ma_nv="NV001",
                tong_so_dong=1,
                so_dong_hop_le=1,
                so_dong_loi=0,
            )
        )
        db.commit()

    p = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-MINI-OK"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    ).json()

    # Sai mã phiên -> 409
    assert (
        client.post(
            "/api/imports/superstore/LO-MINI-OK/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": str(uuid4())},
        ).status_code
        == 409
    )

    # Sai mã băm -> 409
    assert (
        client.post(
            "/api/imports/superstore/LO-MINI-OK/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": "0" * 64, "ma_phien_preview": p["ma_phien_preview"]},
        ).status_code
        == 409
    )

    # Confirm hợp lệ -> 200
    r_ok = client.post(
        "/api/imports/superstore/LO-MINI-OK/confirm",
        headers=admin_hdr,
        json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["trang_thai"] == "CONFIRMED"
    assert r_ok.json()["thong_ke"]["ton_dau"] == 2

    # Confirm lặp lần 2 -> 409
    assert (
        client.post(
            "/api/imports/superstore/LO-MINI-OK/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
        ).status_code
        == 409
    )

    # GET /api/imports chỉ trả lô SUPERSTORE, không lẫn lô legacy cũ
    ds_lo = client.get("/api/imports", headers=admin_hdr).json()
    assert [lo["ma_lo"] for lo in ds_lo] == ["LO-MINI-OK"]
    assert client.get("/api/imports/LO-LEGACY-OLD", headers=admin_hdr).status_code == 404
    ct = client.get("/api/imports/LO-MINI-OK", headers=admin_hdr)
    assert ct.status_code == 200 and ct.json()["trang_thai"] == "CONFIRMED"


def test_confirm_va_preview_tu_choi_khi_db_co_du_lieu_xung_dot(superstore_client):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    p = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-CONFLICT"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    ).json()

    with SessionLocal() as db:
        db.add(LoaiSP(ma_loai_sp="LSP-CONFLICT", ten_loai_sp="Loại đã tồn tại"))
        db.commit()

    assert (
        client.post(
            "/api/imports/superstore/LO-CONFLICT/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/imports/superstore/preview",
            headers=admin_hdr,
            data={"ma_lo": "LO-CONFLICT-2"},
            files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
        ).status_code
        == 409
    )


def test_confirm_rollback_toan_bo_khi_loi_giua_chung(superstore_client, monkeypatch):
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    p = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-ROLLBACK"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    ).json()

    goc_chen = ss_service.chen_theo_lo_sql

    def chen_gia_lap_loi(db, model, ds_ban_ghi):
        if model is LichSuKho:
            raise SQLAlchemyError("Giả lập lỗi ghi nhật ký tồn đầu giữa giao dịch")
        return goc_chen(db, model, ds_ban_ghi)

    monkeypatch.setattr(ss_service, "chen_theo_lo_sql", chen_gia_lap_loi)

    with pytest.raises(SQLAlchemyError):
        client.post(
            "/api/imports/superstore/LO-ROLLBACK/confirm",
            headers=admin_hdr,
            json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
        )

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SanPham)) == 0
        assert db.scalar(select(func.count()).select_from(KhachHang)) == 0
        assert db.scalar(select(func.count()).select_from(DonHang)) == 0
        assert db.scalar(select(func.count()).select_from(ChiTietDonHang)) == 0
        assert db.scalar(select(func.count()).select_from(LichSuKho)) == 0
        assert db.scalar(select(func.count()).select_from(NhanVien)) == 1
        lo = db.get(LoImport, "LO-ROLLBACK")
        assert lo is not None and lo.trang_thai == "PREVIEW"


def test_init_superstore_db_idempotent(superstore_client):
    _, engine = superstore_client
    kq = khoi_tao_admin_toi_thieu_superstore(engine)
    assert kq["da_tao_nv_admin"] is False
    assert kq["da_tao_tk_admin"] is False


# =============================================================================
# 4. Kiểm thử dữ liệu thật Dataset_Superstore.xlsx & toàn bộ nghiệp vụ sau Import
# =============================================================================


def test_import_dataset_superstore_that_va_nghiep_vu_sau_import(superstore_client):
    """Kiểm chứng toàn bộ file thật data/Dataset_Superstore.xlsx và bán/hủy/nhập kho thủ công/kiểm kê/export Excel."""
    assert DUONG_DAN_SUPERSTORE.is_file()
    client, _ = superstore_client
    admin_hdr = dang_nhap(client, "admin_01", "Admin@123")

    r_prev = client.post(
        "/api/imports/superstore/preview",
        headers=admin_hdr,
        data={"ma_lo": "LO-SS-REAL"},
        files={"file": ("Dataset_Superstore.xlsx", DUONG_DAN_SUPERSTORE.read_bytes(), MIME_XLSX)},
    )
    assert r_prev.status_code == 200, r_prev.text
    p = r_prev.json()
    tk = p["thong_ke"]
    assert tk["nhan_vien"] == 13
    assert tk["tai_khoan"] == 12
    assert tk["khach_hang"] == 793
    assert tk["loai_san_pham"] == 17
    assert tk["nha_cung_cap"] == 3
    assert tk["san_pham"] == 1862
    assert tk["don_hang"] == 5009
    assert tk["chi_tiet_don_hang"] == 9986
    assert tk["ton_dau"] == 1862
    assert tk["tong_ton_kho"] == 487913
    assert tk["tong_doanh_thu"] == 59727222326
    assert tk["ngay_bat_dau"] == "2011-01-04"
    assert tk["ngay_ket_thuc"] == "2014-12-31"
    assert p["tong_so_loi"] == 0 and p["tong_so_canh_bao"] == 1

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SanPham)) == 0
        assert db.scalar(select(func.count()).select_from(DonHang)) == 0

    r_conf = client.post(
        "/api/imports/superstore/LO-SS-REAL/confirm",
        headers=admin_hdr,
        json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
    )
    assert r_conf.status_code == 200, r_conf.text
    assert r_conf.json()["trang_thai"] == "CONFIRMED"
    assert r_conf.json()["thong_ke"]["ton_dau"] == 1862

    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(NhanVien)) == 13
        assert db.scalar(select(func.count()).select_from(TaiKhoan)) == 12
        assert db.scalar(select(func.count()).select_from(KhachHang)) == 793
        assert db.scalar(select(func.count()).select_from(LoaiSP)) == 17
        assert db.scalar(select(func.count()).select_from(NhaCungCap)) == 3
        assert db.scalar(select(func.count()).select_from(SanPham)) == 1862
        assert db.scalar(select(func.count()).select_from(DonHang)) == 5009
        assert db.scalar(select(func.count()).select_from(ChiTietDonHang)) == 9986
        assert int(db.scalar(select(func.sum(SanPham.ton_kho))) or 0) == 487913
        assert int(db.scalar(select(func.sum(DonHang.thanh_tien))) or 0) == 59727222326
        assert (
            db.scalar(
                select(func.count())
                .select_from(LichSuKho)
                .where(
                    LichSuKho.loai_giao_dich == LoaiGiaoDichKho.TON_DAU.value,
                    LichSuKho.nguon_ton_dau == NguonTonDau.HE_THONG.value,
                )
            )
            == 1862
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(LichSuKho)
                .where(LichSuKho.loai_giao_dich == LoaiGiaoDichKho.BAN_HANG.value)
            )
            == 0
        )

    # Khởi tạo tồn đầu lại là idempotent (0 trùng)
    r_init = client.post("/api/inventory/init-opening-stock", headers=admin_hdr)
    assert r_init.status_code == 200
    assert r_init.json()["so_san_pham_da_khoi_tao"] == 0
    assert r_init.json()["so_san_pham_bo_qua"] == 1862

    # Báo cáo doanh thu 2011–2014
    r_rev = client.get(
        "/api/reports/revenue?tu_ngay=2011-01-01&den_ngay=2014-12-31&nhom_theo=year",
        headers=admin_hdr,
    )
    assert r_rev.status_code == 200
    assert int(float(r_rev.json()["tong_doanh_thu"])) == 59727222326
    assert r_rev.json()["so_don_hoan_thanh"] == 5009

    # Chặn hủy đơn lịch sử Superstore (không có BAN_HANG -> 409)
    ton_truoc_huy_ls = client.get("/api/products/TEC-PH-10002075", headers=admin_hdr).json()["ton_kho"]
    assert client.put("/api/orders/CA-2011-100006/cancel", headers=admin_hdr).status_code == 409
    assert client.get("/api/products/TEC-PH-10002075", headers=admin_hdr).json()["ton_kho"] == ton_truoc_huy_ls

    # Staff bán đơn mới -> trừ kho; Admin hủy đơn mới -> hoàn kho
    staff_hdr = dang_nhap(client, "staff_01", "Staff@123")
    ton_goc = client.get("/api/products/OFF-BI-10003350", headers=admin_hdr).json()["ton_kho"]

    assert (
        client.post(
            "/api/orders",
            headers=staff_hdr,
            json={"ma_dh": "DH-SS-NEW-01", "ma_kh": None, "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 2}]},
        ).status_code
        == 201
    )
    assert client.get("/api/products/OFF-BI-10003350", headers=admin_hdr).json()["ton_kho"] == ton_goc - 2

    assert client.put("/api/orders/DH-SS-NEW-01/cancel", headers=admin_hdr).status_code == 200
    assert client.get("/api/products/OFF-BI-10003350", headers=admin_hdr).json()["ton_kho"] == ton_goc

    # Nhập kho thủ công (giữ nguyên) & Điều chỉnh kiểm kê
    assert (
        client.post(
            "/api/products/OFF-BI-10003350/restock",
            headers=admin_hdr,
            json={"so_luong": 5, "ghi_chu": "Nhập kho thủ công sau Superstore"},
        ).status_code
        == 200
    )
    assert client.get("/api/products/OFF-BI-10003350", headers=admin_hdr).json()["ton_kho"] == ton_goc + 5

    assert (
        client.post(
            "/api/inventory/adjustments",
            headers=admin_hdr,
            json={"ma_sp": "OFF-BI-10003350", "so_luong_dieu_chinh": -1, "ly_do": "Kiểm kê định kỳ"},
        ).status_code
        == 201
    )
    assert client.get("/api/products/OFF-BI-10003350", headers=admin_hdr).json()["ton_kho"] == ton_goc + 4

    # Export Excel báo cáo kinh doanh và báo cáo kho
    r_exp_kd = client.get("/api/reports/export/business?tu_ngay=2011-01-01&den_ngay=2014-12-31", headers=admin_hdr)
    assert r_exp_kd.status_code == 200
    wb_kd = openpyxl.load_workbook(io.BytesIO(r_exp_kd.content), data_only=True)
    assert wb_kd["Tổng quan"]["B6"].value == 59727222326

    r_exp_kho = client.get("/api/reports/export/inventory?ma_sp=OFF-BI-10003350", headers=admin_hdr)
    assert r_exp_kho.status_code == 200
    wb_kho = openpyxl.load_workbook(io.BytesIO(r_exp_kho.content), data_only=True)
    assert wb_kho["Xuất nhập tồn"].cell(6, 10).value == ton_goc + 4

    # Tra cứu lịch sử lô Superstore
    r_lot = client.get("/api/imports/LO-SS-REAL", headers=admin_hdr)
    assert r_lot.status_code == 200
    assert r_lot.json()["loai_import"] == "SUPERSTORE"
    assert r_lot.json()["trang_thai"] == "CONFIRMED"
