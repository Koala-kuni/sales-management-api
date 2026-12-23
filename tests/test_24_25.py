"""Thử bán hàng, phân quyền và hoàn kho bằng tài khoản đăng nhập thật của bản demo."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from demo_21 import THU_MUC_GOC
from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, KhachHang, SanPham

SOCKET_PG = os.getenv("TV2_TEST_PG_SOCKET")
URL = "/api/orders"


@pytest.fixture
def ban_hang(client):
    """A tồn 5, B tồn 2, C chỉ còn 1. Tạo hai nhân viên bán hàng độc lập."""
    with SessionLocal() as db:
        db.add(KhachHang(ma_kh="KH01", ho_ten="Nguyễn An"))
        for ma, gia, ton in [("A", 50000, 5), ("B", 30000, 2), ("C", 10000, 1)]:
            db.add(SanPham(ma_sp=ma, ten_sp="Hàng " + ma, ma_ncc="REF21",
                           ma_loai_sp="REF21", don_gia=gia, ton_kho=ton))
        db.commit()
    quyen = {}
    for ten in ["staff", "staff2", "admin"]:
        res = client.post("/api/auth/login", json={
            "ten_dang_nhap": ten + "_demo", "mat_khau": "Demo21@local",
        })
        assert res.status_code == 200
        quyen[ten] = {"Authorization": "Bearer " + res.json()["access_token"]}
    return client, quyen["staff"], quyen["staff2"], quyen["admin"]


def lap_don(*cac_dong):
    return {"chi_tiet": [{"ma_sp": ma, "so_luong": sl} for ma, sl in cac_dong]}


def ton_kho():
    with SessionLocal() as db:
        return [db.get(SanPham, ma).ton_kho for ma in ["A", "B", "C"]]


def test_ban_va_huy(ban_hang):
    client, staff, staff2, admin = ban_hang
    don = lap_don(("B", 1), ("A", 1), ("A", 1)) | {"ma_dh": "DH01", "ma_kh": "KH01"}
    res = client.post(URL, headers=staff, json=don)
    assert res.status_code == 201, res.text
    kq = res.json()
    assert kq["ma_nv"] == "NVSTAFF" and kq["ma_kh"] == "KH01"
    assert kq["thanh_tien"] == 130000 and kq["trang_thai"] == "COMPLETED"
    assert sorted(kq["chi_tiet"], key=lambda x: x["ma_sp"]) == [
        {"ma_sp": "A", "so_luong": 2, "don_gia": 50000},
        {"ma_sp": "B", "so_luong": 1, "don_gia": 30000},
    ]
    assert ton_kho() == [3, 1, 1]
    assert client.put("/api/products/A", headers=admin, json={"don_gia": 60000}).is_success
    url = URL + "/DH01"
    assert client.get(url, headers=staff).json() == kq
    assert client.post(URL, headers=staff, json=don).status_code == 409
    thieu = lap_don(("A", 1), ("B", 2))
    assert client.post(URL, headers=admin, json=thieu).status_code == 409
    assert client.put(url + "/cancel", headers=staff).status_code == 403
    assert ton_kho() == [3, 1, 1]
    with SessionLocal() as db:
        assert db.query(DonHang).count() == 1
        assert db.query(ChiTietDonHang).count() == 2
    res = client.put(url + "/cancel", headers=admin)
    assert res.status_code == 200, res.text
    assert res.json()["trang_thai"] == "CANCELLED" and res.json()["ngay_huy"]
    assert ton_kho() == [5, 2, 1]
    assert client.put(url + "/cancel", headers=admin).status_code == 409
    assert ton_kho() == [5, 2, 1]
    assert client.get(url, headers=staff).json() == res.json()
    assert client.get(url, headers=staff2).status_code == 404


def test_quyen_xem(ban_hang):
    client, staff, staff2, admin = ban_hang
    assert client.get(URL).status_code == 401
    for nguoi, ma in [(staff, "DH1"), (staff2, "DH2"), (admin, "DH3")]:
        res = client.post(URL, headers=nguoi, json=lap_don(("A", 1)) | {"ma_dh": ma})
        assert res.status_code == 201, res.text
    for nguoi, ds_ma in [(staff, ["DH1"]), (staff2, ["DH2"]), (admin, ["DH1", "DH2", "DH3"])]:
        ds = client.get(URL + "?ma_nv=NVSTAFF2", headers=nguoi).json()
        assert sorted(d["ma_dh"] for d in ds) == ds_ma
        for ma in ["DH1", "DH2", "DH3", "SAI"]:
            res = client.get(URL + "/" + ma, headers=nguoi)
            assert res.status_code == (200 if ma in ds_ma else 404)
    assert client.get(URL + "?bo_qua=1", headers=staff).json() == []
    assert client.put(URL + "/SAI/cancel", headers=admin).status_code == 404


def test_tu_choi_du_lieu_sai(ban_hang):
    client, staff, _, admin = ban_hang
    don = lap_don(("A", 1))
    for sai in [lap_don(), lap_don(("A", 0)), lap_don(("A", -1)), lap_don(("A", True)),
                lap_don(("A", 1.5)), don | {"ma_nv": "NVADMIN"}, don | {"thanh_tien": 1},
                {"chi_tiet": [{"ma_sp": "A", "so_luong": 1, "don_gia": 1}]}]:
        assert client.post(URL, headers=staff, json=sai).status_code == 422
    for sai in [don | {"ma_kh": "SAI"}, lap_don(("A", 1), ("SAI", 1))]:
        assert client.post(URL, headers=staff, json=sai).status_code == 404
    assert client.post(URL, headers=staff, json=lap_don(("A", 3), ("A", 3))).status_code == 409
    assert client.put("/api/products/B", headers=admin, json={"dang_kinh_doanh": False}).is_success
    assert client.post(URL, headers=staff, json=lap_don(("A", 1), ("B", 1))).status_code == 409
    assert ton_kho() == [5, 2, 1]
    assert client.get(URL, headers=admin).json() == []


def test_hoan_kho_that_bai(ban_hang):
    client, staff, _, admin = ban_hang
    res = client.post(URL, headers=staff, json=lap_don(("A", 1), ("B", 1)))
    url = URL + "/" + res.json()["ma_dh"]
    assert client.post("/api/products/B/restock", headers=admin,
                       json={"so_luong": 2**31 - 2}).is_success
    assert client.put(url + "/cancel", headers=admin).status_code == 409
    assert ton_kho() == [4, 2**31 - 1, 1]
    assert client.get(url, headers=staff).json()["trang_thai"] == "COMPLETED"


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để thử khóa dòng đồng thời")
def test_mua_va_huy_dong_thoi(ban_hang):
    client, staff, staff2, admin = ban_hang
    bat_dau = Barrier(2, timeout=10)

    def mua(nguoi):
        bat_dau.wait()
        return client.post(URL, headers=nguoi, json=lap_don(("C", 1)))

    def huy(url):
        bat_dau.wait()
        return client.put(url, headers=admin)

    with ThreadPoolExecutor(max_workers=2) as nhom:
        ds = list(nhom.map(mua, [staff, staff2]))
        assert sorted(r.status_code for r in ds) == [201, 409]
        assert ton_kho() == [5, 2, 0]
        don = client.get(URL, headers=admin).json()
        assert len(don) == 1 and don[0]["thanh_tien"] == 10000
        url = URL + "/" + don[0]["ma_dh"] + "/cancel"
        ds = list(nhom.map(huy, [url, url]))
        assert sorted(r.status_code for r in ds) == [200, 409]
        assert ton_kho() == [5, 2, 1]


def test_postman_don_hang(client):
    """Chạy đúng thứ tự yêu cầu Postman với ba token riêng biệt."""
    duong_dan = THU_MUC_GOC / "postman/TV2_2_4_2_5.postman_collection.json"
    bo_thu = json.loads(duong_dan.read_text(encoding="utf-8"))
    bien = {}
    for muc in bo_thu["item"]:
        req = muc["request"]
        url = req["url"].replace("{{baseUrl}}", "")
        headers = {}
        for h in req["header"]:
            gia_tri = h["value"]
            for ten_bien, token in bien.items():
                gia_tri = gia_tri.replace("{{" + ten_bien + "}}", token)
            headers[h["key"]] = gia_tri
        raw = req.get("body", {}).get("raw")
        res = client.request(req["method"], url, headers=headers, content=raw)
        script = muc["event"][0]["script"]["exec"][0]
        assert res.status_code == int(script.split("status(")[1].split(")")[0]), muc["name"]
        if url == "/api/auth/login":
            ten = json.loads(raw)["ten_dang_nhap"].removesuffix("_demo")
            bien[ten + "Token"] = res.json()["access_token"]
        if muc["name"].startswith("Tồn "):
            assert res.json()["ton_kho"] == int(muc["name"].split()[-1])
