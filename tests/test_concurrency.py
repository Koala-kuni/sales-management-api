"""Kiểm thử đồng thời trên PostgreSQL: mua/hủy đơn, nhập/kiểm kê kho, preview/confirm và chống trùng TON_DAU."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.database import SessionLocal
from app.main import app as fastapi_app
from app.models import KhachHang, LichSuKho, LoaiGiaoDichKho, SanPham
from tests.helpers.auth import dang_nhap
from tests.helpers.database import SOCKET_PG, lay_engine_hien_tai
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx
from tests.helpers.sample_data import tao_sp_truc_tiep_db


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
    """Hai luồng nhập kho đồng thời trên PostgreSQL không làm mất cập nhật (lost update)."""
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


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử xác nhận/preview đồng thời")
def test_confirm_va_preview_dong_thoi(client):
    """Hai confirm đồng thời chỉ 1 thành công; preview + confirm đồng thời luôn trả [200, 409]."""
    admin = dang_nhap(client, "admin")
    client.post(
        "/api/products",
        headers=admin,
        json={
            "ma_sp": "SP-PG-IMP",
            "ten_sp": "SP đồng thời",
            "ma_loai_sp": "REF21",
            "ma_ncc": "REF21",
            "don_gia": 50000,
            "ton_kho": 10,
        },
    )
    file_lo = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP-PG-IMP", 5]])

    p1 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-PG-22"},
        files={"file": ("lo22.xlsx", file_lo, MIME_XLSX)},
    ).json()
    bat_dau = Barrier(2, timeout=10)

    def gui_confirm(_):
        bat_dau.wait()
        return client.post(
            "/api/imports/LO-PG-22/confirm",
            headers=admin,
            json={"ma_bam_file": p1["ma_bam_file"], "ma_phien_preview": p1["ma_phien_preview"]},
        )

    with ThreadPoolExecutor(max_workers=2) as nhom:
        kq = list(nhom.map(gui_confirm, [1, 2]))
        assert sorted(r.status_code for r in kq) == [200, 409]
    assert client.get("/api/products/SP-PG-IMP", headers=admin).json()["ton_kho"] == 15

    p2 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-PG-23"},
        files={"file": ("lo23.xlsx", file_lo, MIME_XLSX)},
    ).json()
    bat_dau2 = Barrier(2, timeout=10)

    def chay_confirm():
        bat_dau2.wait()
        return client.post(
            "/api/imports/LO-PG-23/confirm",
            headers=admin,
            json={"ma_bam_file": p2["ma_bam_file"], "ma_phien_preview": p2["ma_phien_preview"]},
        )

    def chay_preview():
        bat_dau2.wait()
        return client.post(
            "/api/imports/restock/preview",
            headers=admin,
            data={"ma_lo": "LO-PG-23"},
            files={"file": ("lo23.xlsx", file_lo, MIME_XLSX)},
        )

    with ThreadPoolExecutor(max_workers=2) as nhom:
        f1 = nhom.submit(chay_confirm)
        f2 = nhom.submit(chay_preview)
        r_c, r_p = f1.result(), f2.result()

    assert sorted([r_c.status_code, r_p.status_code]) == [200, 409]
    lo_sau = client.get("/api/imports/LO-PG-23", headers=admin).json()
    if r_c.status_code == 200:
        assert lo_sau["trang_thai"] == "CONFIRMED" and len(lo_sau["ket_qua_thuc_thi"]) == 1
        assert client.get("/api/products/SP-PG-IMP", headers=admin).json()["ton_kho"] == 20
    else:
        assert lo_sau["trang_thai"] == "PREVIEW"
        assert client.get("/api/products/SP-PG-IMP", headers=admin).json()["ton_kho"] == 15


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm thử điều phối khóa dòng")
def test_preview_khong_ghi_de_lo_da_xac_nhan(client):
    """Preview B tạm dừng trước SELECT FOR UPDATE; Confirm A commit -> Preview B phải trả 409 và không ghi đè lô A."""
    admin = dang_nhap(client, "admin")
    file_a = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 5, "File A"]])
    file_b = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 9, "File B"]])

    prev_a = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "L1"},
        files={"file": ("file_a.xlsx", file_a, MIME_XLSX)},
    ).json()

    engine = lay_engine_hien_tai()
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
            conn.info["la_preview_b"] = True
            return
        if conn.info.get("la_preview_b") and not preview_b_san_sang.is_set():
            preview_b_san_sang.set()
            cho_preview_b_chay.wait(timeout=10)

    def chay_preview_b():
        with TestClient(fastapi_app) as client_b:
            return client_b.post(
                "/api/imports/restock/preview",
                headers=admin,
                data={"ma_lo": "L1"},
                files={"file": ("file_b.xlsx", file_b, MIME_XLSX)},
            )

    event.listen(engine, "before_cursor_execute", truoc_sql)
    try:
        dang_theo_doi.set()
        with ThreadPoolExecutor(max_workers=1) as nhom:
            future_b = nhom.submit(chay_preview_b)
            assert preview_b_san_sang.wait(timeout=10)
            r_confirm_a = client.post(
                "/api/imports/L1/confirm",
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
    lo_sau = client.get("/api/imports/L1", headers=admin).json()
    assert lo_sau["trang_thai"] == "CONFIRMED"
    assert lo_sau["ma_bam_file"] == prev_a["ma_bam_file"]
    assert lo_sau["ma_phien_preview"] == prev_a["ma_phien_preview"]
    assert [d["so_luong_nhap"] for d in lo_sau["du_lieu_xem_truoc"]] == [5]
    assert [d["so_luong_nhap"] for d in lo_sau["ket_qua_thuc_thi"]] == [5]
    assert lo_sau["ten_file"] == "file_a.xlsx"
    with SessionLocal() as db:
        assert db.get(SanPham, "SP21").ton_kho == 5
        ds = list(
            db.scalars(
                select(LichSuKho).where(
                    LichSuKho.ma_sp == "SP21",
                    LichSuKho.loai_giao_dich == LoaiGiaoDichKho.NHAP_EXCEL.value,
                )
            )
        )
        assert len(ds) == 1 and ds[0].so_luong_thay_doi == 5 and ds[0].ma_lo == "L1"


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm thử điều phối khóa dòng")
def test_preview_moi_commit_truoc_confirm_phien_cu(client):
    """Confirm A bị giữ trước khóa dòng; Preview B commit phiên mới -> Confirm A trả 409, sau đó Confirm B thành công."""
    admin = dang_nhap(client, "admin")
    file_a = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 5, "File A"]])
    file_b = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 9, "File B"]])

    prev_a = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "L1_B"},
        files={"file": ("file_a.xlsx", file_a, MIME_XLSX)},
    ).json()

    engine = lay_engine_hien_tai()
    confirm_a_truoc_khoa = threading.Event()
    cho_confirm_a_chay = threading.Event()
    dang_theo_doi = threading.Event()

    def truoc_sql(conn, cursor, statement, parameters, context, executemany):
        if not dang_theo_doi.is_set():
            return
        sql_thuong = " ".join(statement.lower().split())
        if "from lo_import" not in sql_thuong:
            return
        if "for update" not in sql_thuong:
            conn.info["la_preview_b_23b"] = True
            return
        if not conn.info.get("la_preview_b_23b") and not confirm_a_truoc_khoa.is_set():
            confirm_a_truoc_khoa.set()
            cho_confirm_a_chay.wait(timeout=10)

    def chay_confirm_a():
        with TestClient(fastapi_app) as client_c:
            return client_c.post(
                "/api/imports/L1_B/confirm",
                headers=admin,
                json={"ma_bam_file": prev_a["ma_bam_file"], "ma_phien_preview": prev_a["ma_phien_preview"]},
            )

    event.listen(engine, "before_cursor_execute", truoc_sql)
    try:
        dang_theo_doi.set()
        with ThreadPoolExecutor(max_workers=1) as nhom:
            future_a = nhom.submit(chay_confirm_a)
            assert confirm_a_truoc_khoa.wait(timeout=10)
            r_preview_b = client.post(
                "/api/imports/restock/preview",
                headers=admin,
                data={"ma_lo": "L1_B"},
                files={"file": ("file_b.xlsx", file_b, MIME_XLSX)},
            )
            cho_confirm_a_chay.set()
            r_confirm_a = future_a.result(timeout=10)
    finally:
        cho_confirm_a_chay.set()
        dang_theo_doi.clear()
        event.remove(engine, "before_cursor_execute", truoc_sql)

    assert r_preview_b.status_code == 200 and r_confirm_a.status_code == 409
    prev_b = r_preview_b.json()
    lo_giua = client.get("/api/imports/L1_B", headers=admin).json()
    assert lo_giua["trang_thai"] == "PREVIEW"
    assert lo_giua["ma_phien_preview"] == prev_b["ma_phien_preview"]
    assert [d["so_luong_nhap"] for d in lo_giua["du_lieu_xem_truoc"]] == [9]
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 0

    assert (
        client.post(
            "/api/imports/L1_B/confirm",
            headers=admin,
            json={"ma_bam_file": prev_b["ma_bam_file"], "ma_phien_preview": prev_b["ma_phien_preview"]},
        ).status_code
        == 200
    )
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 9


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm thử điều phối khóa dòng")
def test_preview_file_loi_khong_ghi_de_lo_da_xac_nhan(client):
    """Preview file lỗi (-9) tạm dừng trước khóa dòng; Confirm A commit -> Preview lỗi trả 409, không chuyển INVALID."""
    admin = dang_nhap(client, "admin")
    file_a = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 5, "File A"]])
    file_b_loi = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", -9, "File B lỗi"]])

    prev_a = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "L1_C"},
        files={"file": ("file_a.xlsx", file_a, MIME_XLSX)},
    ).json()

    engine = lay_engine_hien_tai()
    preview_err_san_sang = threading.Event()
    cho_preview_err_chay = threading.Event()
    dang_theo_doi = threading.Event()

    def truoc_sql(conn, cursor, statement, parameters, context, executemany):
        if not dang_theo_doi.is_set():
            return
        sql_thuong = " ".join(statement.lower().split())
        if "from lo_import" not in sql_thuong:
            return
        if "for update" not in sql_thuong:
            conn.info["la_preview_err_23c"] = True
            return
        if conn.info.get("la_preview_err_23c") and not preview_err_san_sang.is_set():
            preview_err_san_sang.set()
            cho_preview_err_chay.wait(timeout=10)

    def chay_preview_loi():
        with TestClient(fastapi_app) as client_err:
            return client_err.post(
                "/api/imports/restock/preview",
                headers=admin,
                data={"ma_lo": "L1_C"},
                files={"file": ("file_b_loi.xlsx", file_b_loi, MIME_XLSX)},
            )

    event.listen(engine, "before_cursor_execute", truoc_sql)
    try:
        dang_theo_doi.set()
        with ThreadPoolExecutor(max_workers=1) as nhom:
            future_err = nhom.submit(chay_preview_loi)
            assert preview_err_san_sang.wait(timeout=10)
            r_confirm_a = client.post(
                "/api/imports/L1_C/confirm",
                headers=admin,
                json={"ma_bam_file": prev_a["ma_bam_file"], "ma_phien_preview": prev_a["ma_phien_preview"]},
            )
            cho_preview_err_chay.set()
            r_preview_err = future_err.result(timeout=10)
    finally:
        cho_preview_err_chay.set()
        dang_theo_doi.clear()
        event.remove(engine, "before_cursor_execute", truoc_sql)

    assert r_confirm_a.status_code == 200 and r_preview_err.status_code == 409
    lo_sau = client.get("/api/imports/L1_C", headers=admin).json()
    assert lo_sau["trang_thai"] == "CONFIRMED" and lo_sau["danh_sach_loi"] == []
    assert lo_sau["ma_bam_file"] == prev_a["ma_bam_file"]
    assert lo_sau["ma_phien_preview"] == prev_a["ma_phien_preview"]
    assert [d["so_luong_nhap"] for d in lo_sau["ket_qua_thuc_thi"]] == [5]
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 5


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
