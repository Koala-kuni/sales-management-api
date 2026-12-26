"""Kiểm thử đồng thời trên PostgreSQL: mua/hủy đơn, nhập/kiểm kê kho, Superstore preview/confirm và TON_DAU."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.database import SessionLocal
from app.main import app as fastapi_app
from app.models import KhachHang, LichSuKho, SanPham
from app.services import superstore_import as ss_service
from scripts.init_superstore_db import khoi_tao_admin_toi_thieu_superstore
from tests.helpers.auth import dang_nhap
from tests.helpers.database import SOCKET_PG, lay_engine_hien_tai, tao_engine_pg_schema
from tests.helpers.excel import MIME_XLSX
from tests.helpers.sample_data import tao_sp_truc_tiep_db
from tests.test_superstore_import import tao_mini_superstore_bytes


@pytest.fixture
def pg_superstore_client(monkeypatch, tmp_path):
    """Schema PostgreSQL sạch riêng cho kiểm thử đồng thời Import Superstore."""
    if not SOCKET_PG:
        pytest.skip("Cần PostgreSQL cục bộ để kiểm thử đồng thời Import Superstore")

    monkeypatch.setattr(ss_service, "_THU_MUC_STAGING_MAC_DINH", tmp_path / "staging")
    ten_schema = "test_ss_conc_" + uuid4().hex[:10]
    engine = tao_engine_pg_schema(ten_schema)
    with engine.begin() as conn:
        conn.execute(CreateSchema(ten_schema))
        ten_db = conn.execute(text("SELECT current_database()")).scalar_one()
    monkeypatch.setattr(settings, "SUPERSTORE_DATABASE_NAME", ten_db)

    try:
        SessionLocal.configure(bind=engine)
        khoi_tao_admin_toi_thieu_superstore(engine)
        with TestClient(fastapi_app) as c:
            yield c, engine
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(ten_schema, cascade=True))
        engine.dispose()


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử khóa dòng đồng thời")
def test_mua_va_huy_don_dong_thoi(client):
    """Hai giao dịch mua cùng 1 sản phẩm tồn cuối cùng chỉ 1 thành công; 2 giao dịch hủy cùng đơn chỉ 1 hoàn kho."""
    with SessionLocal() as db:
        db.add(KhachHang(ma_kh="KH01", ho_ten="Nguyễn An"))
        db.add(
            SanPham(
                ma_sp="C",
                ten_sp="Hàng C",
                ma_ncc="REF21",
                ma_loai_sp="REF21",
                don_gia=10000,
                ton_kho=1,
            )
        )
        db.commit()

    staff = dang_nhap(client, "staff")
    staff2 = dang_nhap(client, "staff2")
    admin = dang_nhap(client, "admin")
    bat_dau = Barrier(2, timeout=10)

    def mua(nguoi):
        bat_dau.wait()
        return client.post("/api/orders", headers=nguoi, json={"chi_tiet": [{"ma_sp": "C", "so_luong": 1}]})

    def huy(url):
        bat_dau.wait()
        return client.put(url, headers=admin)

    with ThreadPoolExecutor(max_workers=2) as nhom:
        ds = list(nhom.map(mua, [staff, staff2]))
        assert sorted(r.status_code for r in ds) == [201, 409]
        with SessionLocal() as db:
            assert db.get(SanPham, "C").ton_kho == 0
        don = client.get("/api/orders", headers=admin).json()
        assert len(don) == 1 and don[0]["thanh_tien"] == 10000
        url = "/api/orders/" + don[0]["ma_dh"] + "/cancel"
        ds = list(nhom.map(huy, [url, url]))
        assert sorted(r.status_code for r in ds) == [200, 409]
        with SessionLocal() as db:
            assert db.get(SanPham, "C").ton_kho == 1


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử khóa dòng đồng thời")
def test_nhap_va_dieu_chinh_kho_dong_thoi(client):
    """Hai luồng nhập kho thủ công đồng thời trên PostgreSQL không làm mất cập nhật (lost update)."""
    admin = dang_nhap(client, "admin")
    client.post(
        "/api/products",
        headers=admin,
        json={
            "ma_sp": "SP-PG-CONC",
            "ten_sp": "Sản phẩm thử đồng thời",
            "ma_loai_sp": "REF21",
            "ma_ncc": "REF21",
            "don_gia": 50000,
            "ton_kho": 10,
        },
    )
    bat_dau = Barrier(2, timeout=10)

    def cong_ton(so_luong: int):
        bat_dau.wait()
        return client.post("/api/products/SP-PG-CONC/restock", headers=admin, json={"so_luong": so_luong})

    with ThreadPoolExecutor(max_workers=2) as nhom:
        kq = list(nhom.map(cong_ton, [4, 6]))
        assert [r.status_code for r in kq] == [200, 200]

    assert client.get("/api/products/SP-PG-CONC", headers=admin).json()["ton_kho"] == 20
    card = client.get("/api/inventory/products/SP-PG-CONC/card", headers=admin).json()
    assert card["ton_cuoi_ky"] == 20 and len(card["lich_su"]) == 3


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử xác nhận Superstore đồng thời")
def test_confirm_superstore_dong_thoi(pg_superstore_client):
    """Hai request Confirm đồng thời cùng lô Superstore: đúng 1 thành công (200), 1 bị chặn (409)."""
    client, _ = pg_superstore_client
    admin = dang_nhap(client, "admin_01", "Admin@123")

    p = client.post(
        "/api/imports/superstore/preview",
        headers=admin,
        data={"ma_lo": "LO-PG-SS-22"},
        files={"file": ("mini.xlsx", tao_mini_superstore_bytes(), MIME_XLSX)},
    ).json()
    bat_dau = Barrier(2, timeout=10)

    def gui_confirm(_):
        bat_dau.wait()
        with TestClient(fastapi_app) as c:
            return c.post(
                "/api/imports/superstore/LO-PG-SS-22/confirm",
                headers=admin,
                json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
            )

    with ThreadPoolExecutor(max_workers=2) as nhom:
        kq = list(nhom.map(gui_confirm, [1, 2]))
    assert sorted(r.status_code for r in kq) == [200, 409]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SanPham)) == 2
        assert db.scalar(select(func.count()).select_from(LichSuKho)) == 2


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm thử điều phối khóa dòng Superstore")
def test_preview_superstore_khong_ghi_de_lo_da_xac_nhan(pg_superstore_client):
    """Preview B tạm dừng trước SELECT FOR UPDATE; Confirm A commit -> Preview B trả 409 và không ghi đè lô A."""
    client, engine = pg_superstore_client
    admin = dang_nhap(client, "admin_01", "Admin@123")

    file_a = tao_mini_superstore_bytes(so_luong_sp1=15)
    file_b = tao_mini_superstore_bytes(so_luong_sp1=25)

    prev_a = client.post(
        "/api/imports/superstore/preview",
        headers=admin,
        data={"ma_lo": "LO-SS-RACE"},
        files={"file": ("file_a.xlsx", file_a, MIME_XLSX)},
    ).json()

    preview_b_san_sang = threading.Event()
    cho_preview_b_chay = threading.Event()
    dang_theo_doi = threading.Event()

    def truoc_sql(conn, cursor, statement, parameters, context, executemany):
        if not dang_theo_doi.is_set():
            return
        sql_thuong = " ".join(statement.lower().split())
        if "from lo_import" not in sql_thuong:
            return
        if "for update" not in sql_thuong:
            conn.info["la_preview_b_ss"] = True
            return
        if conn.info.get("la_preview_b_ss") and not preview_b_san_sang.is_set():
            preview_b_san_sang.set()
            cho_preview_b_chay.wait(timeout=10)

    def chay_preview_b():
        with TestClient(fastapi_app) as client_b:
            return client_b.post(
                "/api/imports/superstore/preview",
                headers=admin,
                data={"ma_lo": "LO-SS-RACE"},
                files={"file": ("file_b.xlsx", file_b, MIME_XLSX)},
            )

    event.listen(engine, "before_cursor_execute", truoc_sql)
    try:
        dang_theo_doi.set()
        with ThreadPoolExecutor(max_workers=1) as nhom:
            future_b = nhom.submit(chay_preview_b)
            assert preview_b_san_sang.wait(timeout=10)
            r_confirm_a = client.post(
                "/api/imports/superstore/LO-SS-RACE/confirm",
                headers=admin,
                json={"ma_bam_file": prev_a["ma_bam_file"], "ma_phien_preview": prev_a["ma_phien_preview"]},
            )
            cho_preview_b_chay.set()
            r_preview_b = future_b.result(timeout=10)
    finally:
        cho_preview_b_chay.set()
        dang_theo_doi.clear()
        event.remove(engine, "before_cursor_execute", truoc_sql)

    assert r_confirm_a.status_code == 200 and r_preview_b.status_code == 409
    lo_sau = client.get("/api/imports/LO-SS-RACE", headers=admin).json()
    assert lo_sau["trang_thai"] == "CONFIRMED"
    assert lo_sau["ma_bam_file"] == prev_a["ma_bam_file"]
    assert lo_sau["ma_phien_preview"] == prev_a["ma_phien_preview"]
    assert lo_sau["ten_file"] == "file_a.xlsx"
    with SessionLocal() as db:
        assert db.get(SanPham, "SP-MINI-01").ton_kho == 15


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử 2 giao dịch đầu tiên đồng thời")
def test_hai_giao_dich_dau_tien_dong_thoi_chi_mot_ton_dau(client):
    """Hai giao dịch đầu tiên chạy đồng thời trên cùng SP chưa có lịch sử chỉ tạo đúng 1 bản ghi TON_DAU."""
    admin = dang_nhap(client, "admin")
    tao_sp_truc_tiep_db("SP-L4-31", 10)
    bat_dau = Barrier(2, timeout=10)

    def nhap(sl: int):
        bat_dau.wait()
        return client.post("/api/products/SP-L4-31/restock", headers=admin, json={"so_luong": sl})

    with ThreadPoolExecutor(max_workers=2) as nhom:
        kq = list(nhom.map(nhap, [3, 4]))
        assert [r.status_code for r in kq] == [200, 200]

    card = client.get("/api/inventory/products/SP-L4-31/card", headers=admin).json()
    ds_ton_dau = [g for g in card["lich_su"] if g["loai_giao_dich"] == "TON_DAU"]
    assert len(ds_ton_dau) == 1 and ds_ton_dau[0]["ton_sau"] == 10 and card["ton_hien_tai"] == 17


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm thử hủy đơn đồng thời")
def test_huy_don_dong_thoi_chi_hoan_kho_mot_lan(client):
    """Hai yêu cầu hủy đơn chạy đồng thời trên PostgreSQL -> chỉ 1 thành công, tồn kho hoàn đúng 1 lần."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    assert client.post("/api/products/SP21/restock", headers=admin, json={"so_luong": 10}).status_code == 200
    assert (
        client.post(
            "/api/orders",
            headers=staff,
            json={"ma_dh": "DH-B01-06", "chi_tiet": [{"ma_sp": "SP21", "so_luong": 4}]},
        ).status_code
        == 201
    )
    bat_dau = Barrier(2, timeout=10)

    def gui_huy(_):
        bat_dau.wait()
        return client.put("/api/orders/DH-B01-06/cancel", headers=admin)

    with ThreadPoolExecutor(max_workers=2) as nhom:
        kq = list(nhom.map(gui_huy, [1, 2]))
        assert sorted(r.status_code for r in kq) == [200, 409]
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 10
