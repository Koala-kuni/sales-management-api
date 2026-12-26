"""Kiểm thử quản lý đơn hàng: tạo đơn, phân quyền xem, trừ tồn, hủy hoàn kho và chặn hủy đơn lịch sử."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, KhachHang, LichSuKho, LoaiGiaoDichKho, SanPham
from tests.helpers.auth import dang_nhap

URL_DON_HANG = "/api/orders"


@pytest.fixture
def ban_hang(client):
    """Chuẩn bị khách hàng KH01, sản phẩm A(5), B(2), C(1) và token 3 tài khoản độc lập."""
    with SessionLocal() as db:
        db.add(KhachHang(ma_kh="KH01", ho_ten="Nguyễn An"))
        for ma, gia, ton in [("A", 50000, 5), ("B", 30000, 2), ("C", 10000, 1)]:
            db.add(
                SanPham(
                    ma_sp=ma,
                    ten_sp="Hàng " + ma,
                    ma_ncc="REF21",
                    ma_loai_sp="REF21",
                    don_gia=gia,
                    ton_kho=ton,
                )
            )
        db.commit()
    return (
        client,
        dang_nhap(client, "staff"),
        dang_nhap(client, "staff2"),
        dang_nhap(client, "admin"),
    )


def _lap_don(*cac_dong):
    return {"chi_tiet": [{"ma_sp": ma, "so_luong": sl} for ma, sl in cac_dong]}


def _ton_kho():
    with SessionLocal() as db:
        return [db.get(SanPham, ma).ton_kho for ma in ["A", "B", "C"]]


def test_ban_hang_va_huy_don_hoan_kho(ban_hang):
    """Kiểm thử gộp dòng SP, chốt giá, trừ tồn, hủy hoàn kho, chống hủy 2 lần và phân quyền xem sau hủy."""
    client, staff, staff2, admin = ban_hang
    don = _lap_don(("B", 1), ("A", 1), ("A", 1)) | {"ma_dh": "DH01", "ma_kh": "KH01"}
    res = client.post(URL_DON_HANG, headers=staff, json=don)
    assert res.status_code == 201, res.text
    kq = res.json()
    assert kq["ma_nv"] == "NVSTAFF" and kq["ma_kh"] == "KH01"
    assert kq["thanh_tien"] == 130000 and kq["trang_thai"] == "COMPLETED"
    assert sorted(kq["chi_tiet"], key=lambda x: x["ma_sp"]) == [
        {"ma_sp": "A", "so_luong": 2, "don_gia": 50000},
        {"ma_sp": "B", "so_luong": 1, "don_gia": 30000},
    ]
    assert _ton_kho() == [3, 1, 1]
    assert client.put("/api/products/A", headers=admin, json={"don_gia": 60000}).is_success
    url = URL_DON_HANG + "/DH01"
    assert client.get(url, headers=staff).json() == kq
    assert client.post(URL_DON_HANG, headers=staff, json=don).status_code == 409
    assert client.post(URL_DON_HANG, headers=admin, json=_lap_don(("A", 1), ("B", 2))).status_code == 409
    assert client.put(url + "/cancel", headers=staff).status_code == 403
    assert _ton_kho() == [3, 1, 1]
    with SessionLocal() as db:
        assert db.query(DonHang).count() == 1
        assert db.query(ChiTietDonHang).count() == 2

    res = client.put(url + "/cancel", headers=admin)
    assert res.status_code == 200, res.text
    assert res.json()["trang_thai"] == "CANCELLED" and res.json()["ngay_huy"]
    assert _ton_kho() == [5, 2, 1]
    assert client.put(url + "/cancel", headers=admin).status_code == 409
    assert _ton_kho() == [5, 2, 1]
    assert client.get(url, headers=staff).json() == res.json()
    assert client.get(url, headers=staff2).status_code == 404


def test_phan_quyen_xem_don_hang(ban_hang):
    """Admin xem mọi đơn; mỗi Staff chỉ xem được đơn do chính mình tạo."""
    client, staff, staff2, admin = ban_hang
    assert client.get(URL_DON_HANG).status_code == 401
    for nguoi, ma in [(staff, "DH1"), (staff2, "DH2"), (admin, "DH3")]:
        res = client.post(URL_DON_HANG, headers=nguoi, json=_lap_don(("A", 1)) | {"ma_dh": ma})
        assert res.status_code == 201, res.text
    for nguoi, ds_ma in [(staff, ["DH1"]), (staff2, ["DH2"]), (admin, ["DH1", "DH2", "DH3"])]:
        ds = client.get(URL_DON_HANG + "?ma_nv=NVSTAFF2", headers=nguoi).json()
        assert sorted(d["ma_dh"] for d in ds) == ds_ma
        for ma in ["DH1", "DH2", "DH3", "SAI"]:
            res = client.get(URL_DON_HANG + "/" + ma, headers=nguoi)
            assert res.status_code == (200 if ma in ds_ma else 404)
    assert client.get(URL_DON_HANG + "?bo_qua=1", headers=staff).json() == []
    assert client.put(URL_DON_HANG + "/SAI/cancel", headers=admin).status_code == 404


def test_tu_choi_du_lieu_don_hang_khong_hop_le(ban_hang):
    """Từ chối chi tiết rỗng, số lượng sai, tự gửi giá/nhân viên, khách/SP không tồn tại, SP ngừng bán."""
    client, staff, _, admin = ban_hang
    don = _lap_don(("A", 1))
    for sai in [
        _lap_don(),
        _lap_don(("A", 0)),
        _lap_don(("A", -1)),
        _lap_don(("A", True)),
        _lap_don(("A", 1.5)),
        don | {"ma_nv": "NVADMIN"},
        don | {"thanh_tien": 1},
        {"chi_tiet": [{"ma_sp": "A", "so_luong": 1, "don_gia": 1}]},
    ]:
        assert client.post(URL_DON_HANG, headers=staff, json=sai).status_code == 422
    for sai in [don | {"ma_kh": "SAI"}, _lap_don(("A", 1), ("SAI", 1))]:
        assert client.post(URL_DON_HANG, headers=staff, json=sai).status_code == 404
    assert client.post(URL_DON_HANG, headers=staff, json=_lap_don(("A", 3), ("A", 3))).status_code == 409
    assert client.put("/api/products/B", headers=admin, json={"dang_kinh_doanh": False}).is_success
    assert client.post(URL_DON_HANG, headers=staff, json=_lap_don(("A", 1), ("B", 1))).status_code == 409
    assert _ton_kho() == [5, 2, 1]
    assert client.get(URL_DON_HANG, headers=admin).json() == []


def test_hoan_kho_that_bai_rollback_trang_thai_don(ban_hang):
    """Nếu hoàn kho bị lỗi tràn giới hạn số nguyên, đơn hàng phải giữ nguyên COMPLETED và rollback tồn kho."""
    client, staff, _, admin = ban_hang
    res = client.post(URL_DON_HANG, headers=staff, json=_lap_don(("A", 1), ("B", 1)))
    url = URL_DON_HANG + "/" + res.json()["ma_dh"]
    assert client.post("/api/products/B/restock", headers=admin, json={"so_luong": 2**31 - 2}).is_success
    assert client.put(url + "/cancel", headers=admin).status_code == 409
    assert _ton_kho() == [4, 2**31 - 1, 1]
    assert client.get(url, headers=staff).json()["trang_thai"] == "COMPLETED"


def test_chan_huy_don_lich_su_khong_co_ban_hang(client):
    """Đơn lịch sử Superstore không có giao dịch BAN_HANG phải bị chặn hủy 409, giữ tồn và doanh thu."""
    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        db.add(
            SanPham(
                ma_sp="TEC-PH-10002075",
                ten_sp="Điện thoại Superstore",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("200000"),
                ton_kho=169,
            )
        )
        db.flush()
        dh = DonHang(
            ma_dh="CA-2011-100006",
            ngay_dh=datetime(2011, 9, 7, 0, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("600000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh.chi_tiet = [
            ChiTietDonHang(ma_sp="TEC-PH-10002075", so_luong=3, don_gia=Decimal("200000"))
        ]
        db.add(dh)
        db.commit()

    assert client.post("/api/inventory/init-opening-stock", headers=admin).status_code == 200
    dt_truoc = client.get("/api/reports/revenue", headers=admin).json()

    r_huy = client.put("/api/orders/CA-2011-100006/cancel", headers=admin)
    assert r_huy.status_code == 409, r_huy.text
    assert "lịch sử xuất kho" in r_huy.json()["detail"].lower()

    assert client.get("/api/products/TEC-PH-10002075", headers=admin).json()["ton_kho"] == 169
    assert client.get("/api/orders/CA-2011-100006", headers=admin).json()["trang_thai"] == "COMPLETED"
    assert client.get("/api/reports/revenue", headers=admin).json() == dt_truoc
    with SessionLocal() as db:
        ds_hoan = list(
            db.scalars(
                select(LichSuKho).where(
                    LichSuKho.ma_dh == "CA-2011-100006",
                    LichSuKho.loai_giao_dich == LoaiGiaoDichKho.HOAN_HUY_DON.value,
                )
            )
        )
        assert ds_hoan == []


def test_huy_don_moi_va_don_gop_nhieu_dong_trung_sp(client):
    """Đơn tạo qua API có nhiều dòng trùng mã sản phẩm được gộp đúng khi hủy và chống hủy lần 2."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    assert client.post("/api/products/SP21/restock", headers=admin, json={"so_luong": 10}).status_code == 200

    r_tao = client.post(
        URL_DON_HANG,
        headers=staff,
        json={
            "ma_dh": "DH-GOP-01",
            "chi_tiet": [{"ma_sp": "SP21", "so_luong": 2}, {"ma_sp": "SP21", "so_luong": 3}],
        },
    )
    assert r_tao.status_code == 201
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 5

    assert client.put("/api/orders/DH-GOP-01/cancel", headers=admin).status_code == 200
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 10
    assert client.put("/api/orders/DH-GOP-01/cancel", headers=admin).status_code == 409
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 10


def test_chan_huy_don_thieu_hoac_sai_so_luong_ban_hang(client):
    """Thiếu BAN_HANG của 1 SP trong đơn nhiều SP hoặc sai tổng số lượng -> 409 và không hoàn một phần."""
    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        sp_a = SanPham(
            ma_sp="B01-A", ten_sp="A", ma_loai_sp="REF21", ma_ncc="REF21", don_gia=Decimal("10000"), ton_kho=10
        )
        sp_b = SanPham(
            ma_sp="B01-B", ten_sp="B", ma_loai_sp="REF21", ma_ncc="REF21", don_gia=Decimal("20000"), ton_kho=10
        )
        db.add_all([sp_a, sp_b])
        db.flush()

        dh4 = DonHang(ma_dh="DH-B01-04", thanh_tien=Decimal("50000"), ma_nv="NVSTAFF", trang_thai="COMPLETED")
        dh4.chi_tiet = [
            ChiTietDonHang(ma_sp="B01-A", so_luong=1, don_gia=Decimal("10000")),
            ChiTietDonHang(ma_sp="B01-B", so_luong=2, don_gia=Decimal("20000")),
        ]
        db.add(dh4)
        db.flush()
        db.add(
            LichSuKho(
                ma_sp="B01-A",
                ma_nv="NVSTAFF",
                loai_giao_dich=LoaiGiaoDichKho.BAN_HANG.value,
                so_luong_thay_doi=-1,
                ton_truoc=11,
                ton_sau=10,
                ma_dh="DH-B01-04",
            )
        )

        dh5 = DonHang(ma_dh="DH-B01-05", thanh_tien=Decimal("30000"), ma_nv="NVSTAFF", trang_thai="COMPLETED")
        dh5.chi_tiet = [ChiTietDonHang(ma_sp="B01-A", so_luong=3, don_gia=Decimal("10000"))]
        db.add(dh5)
        db.flush()
        db.add(
            LichSuKho(
                ma_sp="B01-A",
                ma_nv="NVSTAFF",
                loai_giao_dich=LoaiGiaoDichKho.BAN_HANG.value,
                so_luong_thay_doi=-2,
                ton_truoc=12,
                ton_sau=10,
                ma_dh="DH-B01-05",
            )
        )
        db.commit()

    assert client.put("/api/orders/DH-B01-04/cancel", headers=admin).status_code == 409
    assert client.put("/api/orders/DH-B01-05/cancel", headers=admin).status_code == 409
    assert client.get("/api/products/B01-A", headers=admin).json()["ton_kho"] == 10
    assert client.get("/api/products/B01-B", headers=admin).json()["ton_kho"] == 10
    assert client.get("/api/orders/DH-B01-04", headers=admin).json()["trang_thai"] == "COMPLETED"
    assert client.get("/api/orders/DH-B01-05", headers=admin).json()["trang_thai"] == "COMPLETED"
