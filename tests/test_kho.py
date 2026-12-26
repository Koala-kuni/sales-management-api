"""Kiểm thử nghiệp vụ tồn kho: nhật ký biến động, thẻ kho, kiểm kê, tự ghi tồn đầu và rollback."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.exc import OperationalError

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, LichSuKho, LoaiGiaoDichKho, SanPham
from app.schemas.kho import DieuChinhKhoYeuCau
from app.services.kho import DichVuKho
from tests.helpers.auth import dang_nhap
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx
from tests.helpers.sample_data import tao_sp_truc_tiep_db


def test_phan_quyen_va_bat_bien_lich_su_kho(client):
    """Kiểm tra 401/403, chặn sửa/xóa lịch sử kho (405) và chặn sửa tồn trực tiếp qua PUT sản phẩm (422)."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")

    for method, url, body in [
        ("GET", "/api/inventory/history", None),
        ("GET", "/api/inventory/products/SP21/card", None),
        ("POST", "/api/inventory/init-opening-stock", {}),
        (
            "POST",
            "/api/inventory/adjustments",
            {"ma_sp": "SP21", "so_luong_dieu_chinh": 1, "ly_do": "Kiểm kê thử"},
        ),
    ]:
        assert client.request(method, url, json=body).status_code == 401
        assert client.request(method, url, headers=staff, json=body).status_code == 403

    assert client.put("/api/inventory/history/1", headers=admin, json={}).status_code == 405
    assert client.patch("/api/inventory/history/1", headers=admin, json={}).status_code == 405
    assert client.delete("/api/inventory/history/1", headers=admin).status_code == 405
    assert client.put("/api/products/SP21", headers=admin, json={"ton_kho": 999}).status_code == 422


def test_vong_doi_giao_dich_kho_va_the_kho(client):
    """Kiểm thử đủ 6 loại giao dịch kho, điều chỉnh kiểm kê, chống tồn âm và đối chiếu thẻ kho."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")

    r_tao = client.post(
        "/api/products",
        headers=admin,
        json={
            "ma_sp": "SP-KHO-01",
            "ten_sp": "Bàn làm việc thử nghiệm",
            "ma_loai_sp": "REF21",
            "ma_ncc": "REF21",
            "don_gia": 200000,
            "ton_kho": 10,
        },
    )
    assert r_tao.status_code == 201

    r_nhap = client.post(
        "/api/products/SP-KHO-01/restock",
        headers=admin,
        json={"so_luong": 5, "ghi_chu": "Nhập đợt 1"},
    )
    assert r_nhap.status_code == 200 and r_nhap.json()["ton_kho"] == 15

    assert (
        client.post(
            "/api/orders",
            headers=staff,
            json={"ma_dh": "DH-KHO-1", "chi_tiet": [{"ma_sp": "SP-KHO-01", "so_luong": 4}]},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/orders",
            headers=staff,
            json={"ma_dh": "DH-KHO-ERR", "chi_tiet": [{"ma_sp": "SP-KHO-01", "so_luong": 50}]},
        ).status_code
        == 409
    )

    assert client.put("/api/orders/DH-KHO-1/cancel", headers=admin).status_code == 200
    assert client.put("/api/orders/DH-KHO-1/cancel", headers=admin).status_code == 409

    r_dc1 = client.post(
        "/api/inventory/adjustments",
        headers=admin,
        json={
            "ma_sp": "SP-KHO-01",
            "so_luong_dieu_chinh": -2,
            "ly_do": "Kiểm kê cuối tháng phát hiện thiếu 2 sản phẩm",
        },
    )
    assert r_dc1.status_code == 201
    assert r_dc1.json()["ton_truoc"] == 15 and r_dc1.json()["ton_sau"] == 13

    r_dc2 = client.post(
        "/api/inventory/adjustments",
        headers=admin,
        json={
            "ma_sp": "SP-KHO-01",
            "ton_thuc_te": 16,
            "ly_do": "Tìm thấy thêm 3 sản phẩm ở kho phụ",
        },
    )
    assert r_dc2.status_code == 201
    assert r_dc2.json()["so_luong_thay_doi"] == 3 and r_dc2.json()["ton_sau"] == 16

    assert (
        client.post(
            "/api/inventory/adjustments",
            headers=admin,
            json={"ma_sp": "SP-KHO-01", "so_luong_dieu_chinh": -20, "ly_do": "Không được âm"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/inventory/adjustments",
            headers=admin,
            json={"ma_sp": "SP-KHO-01", "ton_thuc_te": 16, "ly_do": "Không có chênh lệch"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/inventory/adjustments",
            headers=admin,
            json={"ma_sp": "SP-KHO-01", "so_luong_dieu_chinh": 0, "ly_do": "Bằng 0"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/inventory/adjustments",
            headers=admin,
            json={
                "ma_sp": "SP-KHO-01",
                "so_luong_dieu_chinh": 1,
                "ton_thuc_te": 17,
                "ly_do": "Truyền cả hai trường",
            },
        ).status_code
        == 422
    )

    r_card = client.get("/api/inventory/products/SP-KHO-01/card", headers=admin)
    assert r_card.status_code == 200
    card = r_card.json()
    assert card["ton_hien_tai"] == 16
    assert card["ton_dau_ky"] == 10
    assert card["tong_nhap"] == 5
    assert card["tong_xuat_ban"] == 4
    assert card["tong_hoan_huy"] == 4
    assert card["tong_dieu_chinh"] == 1
    assert card["ton_cuoi_ky"] == 16
    assert [gd["loai_giao_dich"] for gd in card["lich_su"]] == [
        "TON_DAU",
        "NHAP_THU_CONG",
        "BAN_HANG",
        "HOAN_HUY_DON",
        "DIEU_CHINH",
        "DIEU_CHINH",
    ]
    assert [gd["ton_sau"] for gd in card["lich_su"]] == [10, 15, 11, 15, 13, 16]

    ds_theo_dh = client.get(
        "/api/inventory/history",
        headers=admin,
        params={"ma_dh": "DH-KHO-1", "sap_xep": "asc"},
    ).json()
    assert [(x["loai_giao_dich"], x["so_luong_thay_doi"]) for x in ds_theo_dh] == [
        ("BAN_HANG", -4),
        ("HOAN_HUY_DON", 4),
    ]
    ma_ls = ds_theo_dh[0]["ma_lich_su"]
    assert client.get(f"/api/inventory/history/{ma_ls}", headers=admin).status_code == 200
    assert client.get("/api/inventory/history/999999", headers=admin).status_code == 404


def test_khoi_tao_ton_dau_superstore_idempotent(client):
    """Khởi tạo tồn đầu không trừ lại đơn lịch sử và chạy lại nhiều lần không tạo bản ghi trùng."""
    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        sp = SanPham(
            ma_sp="SUPER-01",
            ten_sp="Sản phẩm Superstore",
            ma_loai_sp="REF21",
            ma_ncc="REF21",
            don_gia=Decimal("100000"),
            ton_kho=25,
        )
        db.add(sp)
        db.flush()
        dh_cu = DonHang(
            ma_dh="DH-OLD-2014",
            ngay_dh=datetime(2014, 5, 10, 10, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("500000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh_cu.chi_tiet = [
            ChiTietDonHang(ma_sp="SUPER-01", so_luong=5, don_gia=Decimal("100000"))
        ]
        db.add(dh_cu)
        db.commit()

    r1 = client.post("/api/inventory/init-opening-stock", headers=admin)
    assert r1.status_code == 200
    assert r1.json()["so_san_pham_da_khoi_tao"] == 2 and r1.json()["so_san_pham_bo_qua"] == 0

    r2 = client.post("/api/inventory/init-opening-stock", headers=admin)
    assert r2.status_code == 200
    assert r2.json()["so_san_pham_da_khoi_tao"] == 0 and r2.json()["so_san_pham_bo_qua"] == 2

    card = client.get("/api/inventory/products/SUPER-01/card", headers=admin).json()
    assert card["ton_hien_tai"] == 25 and card["ton_dau_ky"] == 25
    assert len(card["lich_su"]) == 1
    assert card["lich_su"][0]["loai_giao_dich"] == "TON_DAU" and card["lich_su"][0]["ton_sau"] == 25


def test_rollback_khi_ghi_nhat_ky_that_bai(client):
    """Nếu commit nhật ký kho gặp lỗi, toàn bộ thay đổi tồn kho phải rollback nguyên tử."""
    with SessionLocal() as db:
        sp = db.get(SanPham, "SP21")
        sp.ton_kho = 10
        db.commit()

    with SessionLocal() as db:
        dv = DichVuKho(db)
        with patch.object(
            db,
            "commit",
            side_effect=OperationalError("COMMIT", {}, Exception("Mất kết nối CSDL giả lập")),
        ):
            with pytest.raises(OperationalError):
                dv.nhap_kho_thu_cong(ma_sp="SP21", so_luong=5, ma_nv="NVADMIN")

    with SessionLocal() as db:
        assert db.get(SanPham, "SP21").ton_kho == 10
        assert list(db.scalars(select(LichSuKho).where(LichSuKho.ma_sp == "SP21"))) == []


def test_sql_khoa_dong_for_update_khi_dieu_chinh_kho(client):
    """Xác minh dịch vụ kiểm kê phát sinh câu lệnh SELECT ... FOR UPDATE trên PostgreSQL."""
    with SessionLocal() as db:
        ds_sql: list[str] = []

        @event.listens_for(db, "do_orm_execute")
        def bat_sql(trang_thai):
            ds_sql.append(str(trang_thai.statement.compile(dialect=dialect())))

        DichVuKho(db).dieu_chinh_ton_kho(
            DieuChinhKhoYeuCau(
                ma_sp="SP21",
                so_luong_dieu_chinh=3,
                ly_do="Kiểm tra SQL khóa dòng FOR UPDATE",
            ),
            ma_nv="NVADMIN",
        )
        assert any("FOR UPDATE" in sql for sql in ds_sql)


def test_nhap_thu_cong_tu_ghi_ton_dau_va_init_khong_trung(client):
    """Sản phẩm có sẵn chưa có lịch sử: nhập thủ công phải tự ghi TON_DAU trước và init sau đó không tạo trùng."""
    admin = dang_nhap(client, "admin")
    tao_sp_truc_tiep_db("SP-L4-24", 10)

    r_nhap = client.post(
        "/api/products/SP-L4-24/restock",
        headers=admin,
        json={"so_luong": 5, "ghi_chu": "Nhập lần đầu"},
    )
    assert r_nhap.status_code == 200 and r_nhap.json()["ton_kho"] == 15

    assert client.post("/api/inventory/init-opening-stock", headers=admin).status_code == 200
    assert client.post("/api/inventory/init-opening-stock", headers=admin).status_code == 200

    card = client.get("/api/inventory/products/SP-L4-24/card", headers=admin).json()
    assert card["ton_dau_ky"] == 10 and card["tong_nhap"] == 5 and card["ton_cuoi_ky"] == 15
    assert [
        (g["loai_giao_dich"], g["ton_truoc"], g["so_luong_thay_doi"], g["ton_sau"])
        for g in card["lich_su"]
    ] == [
        ("TON_DAU", 0, 10, 10),
        ("NHAP_THU_CONG", 10, 5, 15),
    ]


def test_ban_hang_lan_dau_tu_ghi_ton_dau(client):
    """Sản phẩm chưa có lịch sử, bán hàng lần đầu phải tự ghi TON_DAU trước BAN_HANG."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    tao_sp_truc_tiep_db("SP-L4-25", 10)

    res = client.post(
        "/api/orders",
        headers=staff,
        json={"ma_dh": "DH-L4-25", "chi_tiet": [{"ma_sp": "SP-L4-25", "so_luong": 4}]},
    )
    assert res.status_code == 201

    card = client.get("/api/inventory/products/SP-L4-25/card", headers=admin).json()
    assert [
        (g["loai_giao_dich"], g["ton_truoc"], g["so_luong_thay_doi"], g["ton_sau"])
        for g in card["lich_su"]
    ] == [
        ("TON_DAU", 0, 10, 10),
        ("BAN_HANG", 10, -4, 6),
    ]


def test_nhap_excel_lan_dau_tu_ghi_ton_dau(client):
    """Sản phẩm chưa có lịch sử, nhập Excel lần đầu phải tự ghi TON_DAU trước NHAP_EXCEL."""
    admin = dang_nhap(client, "admin")
    tao_sp_truc_tiep_db("SP-L4-26", 12)

    file_bytes = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP-L4-26", 5]])
    r_prev = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-L4-26"},
        files={"file": ("l4_26.xlsx", file_bytes, MIME_XLSX)},
    )
    assert r_prev.status_code == 200
    prev = r_prev.json()
    r_conf = client.post(
        "/api/imports/LO-L4-26/confirm",
        headers=admin,
        json={"ma_bam_file": prev["ma_bam_file"], "ma_phien_preview": prev["ma_phien_preview"]},
    )
    assert r_conf.status_code == 200, r_conf.text

    card = client.get("/api/inventory/products/SP-L4-26/card", headers=admin).json()
    assert [
        (g["loai_giao_dich"], g["ton_truoc"], g["so_luong_thay_doi"], g["ton_sau"])
        for g in card["lich_su"]
    ] == [
        ("TON_DAU", 0, 12, 12),
        ("NHAP_EXCEL", 12, 5, 17),
    ]


def test_dieu_chinh_kiem_ke_va_ton_dau_bang_0(client):
    """Điều chỉnh kiểm kê phải tự ghi TON_DAU trước DIEU_CHINH, kể cả khi số dư đầu bằng 0."""
    admin = dang_nhap(client, "admin")
    tao_sp_truc_tiep_db("SP-L4-27", 8)
    tao_sp_truc_tiep_db("SP-L4-28", 0)

    r_dc1 = client.post(
        "/api/inventory/adjustments",
        headers=admin,
        json={"ma_sp": "SP-L4-27", "so_luong_dieu_chinh": -2, "ly_do": "Kiểm kê thiếu 2"},
    )
    assert r_dc1.status_code == 201
    card27 = client.get("/api/inventory/products/SP-L4-27/card", headers=admin).json()
    assert [
        (g["loai_giao_dich"], g["ton_truoc"], g["so_luong_thay_doi"], g["ton_sau"])
        for g in card27["lich_su"]
    ] == [
        ("TON_DAU", 0, 8, 8),
        ("DIEU_CHINH", 8, -2, 6),
    ]

    assert (
        client.post("/api/products/SP-L4-28/restock", headers=admin, json={"so_luong": 3}).status_code
        == 200
    )
    card28 = client.get("/api/inventory/products/SP-L4-28/card", headers=admin).json()
    assert [
        (g["loai_giao_dich"], g["ton_truoc"], g["so_luong_thay_doi"], g["ton_sau"])
        for g in card28["lich_su"]
    ] == [
        ("TON_DAU", 0, 0, 0),
        ("NHAP_THU_CONG", 0, 3, 3),
    ]


def test_rollback_ca_ton_dau_khi_giao_dich_chinh_that_bai(client):
    """Nếu giao dịch chính thất bại sau khi chèn TON_DAU, transaction phải rollback cả TON_DAU."""
    tao_sp_truc_tiep_db("SP-L4-30", 10)

    with SessionLocal() as db:
        dv = DichVuKho(db)
        with patch.object(
            db,
            "commit",
            side_effect=OperationalError("COMMIT", {}, Exception("Lỗi giả lập sau khi tạo TON_DAU")),
        ):
            with pytest.raises(OperationalError):
                dv.nhap_kho_thu_cong(ma_sp="SP-L4-30", so_luong=5, ma_nv="NVADMIN")

    with SessionLocal() as db:
        assert db.get(SanPham, "SP-L4-30").ton_kho == 10
        assert list(db.scalars(select(LichSuKho).where(LichSuKho.ma_sp == "SP-L4-30"))) == []


def test_lich_su_cu_thieu_ton_dau_khong_ghi_sai_bang_ton_hien_tai(client):
    """Sản phẩm đã có lịch sử cũ nhưng thiếu TON_DAU: cảnh báo rõ và không ghi sai bằng tồn hiện tại."""
    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        db.add(
            SanPham(
                ma_sp="SP-L4-32",
                ten_sp="SP lịch sử cũ thiếu TON_DAU",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("100000"),
                ton_kho=15,
            )
        )
        db.flush()
        db.add(
            LichSuKho(
                ma_sp="SP-L4-32",
                thoi_gian=datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc),
                ma_nv="NVADMIN",
                loai_giao_dich=LoaiGiaoDichKho.NHAP_THU_CONG.value,
                so_luong_thay_doi=5,
                ton_truoc=10,
                ton_sau=15,
                ghi_chu="Giao dịch cũ từ trước bản vá",
            )
        )
        db.commit()

    r_init = client.post("/api/inventory/init-opening-stock", headers=admin)
    assert r_init.status_code == 200, r_init.text
    kq = r_init.json()
    assert "SP-L4-32" in kq["san_pham_thieu_ton_dau"]
    assert kq["canh_bao"]

    with SessionLocal() as db:
        ds = list(
            db.scalars(
                select(LichSuKho)
                .where(LichSuKho.ma_sp == "SP-L4-32")
                .order_by(LichSuKho.ma_lich_su.asc())
            )
        )
        assert [g.loai_giao_dich for g in ds] == ["NHAP_THU_CONG"]
