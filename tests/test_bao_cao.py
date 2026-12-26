"""Kiểm thử API Báo cáo & Thống kê: doanh thu, top SP, nhân viên, loại SP, báo cáo kho quá khứ, múi giờ và ngày biên."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from decimal import Decimal

import openpyxl
import pytest
from sqlalchemy import select, text

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, LichSuKho, LoaiGiaoDichKho, LoaiSP, SanPham
from app.services.bao_cao import DichVuBaoCao
from tests.helpers.auth import dang_nhap
from tests.helpers.database import SOCKET_PG


@pytest.fixture
def du_lieu_bao_cao(client):
    """Chuẩn bị 2 loại SP, 2 sản phẩm và 3 đơn hàng (2 COMPLETED, 1 CANCELLED)."""
    with SessionLocal() as db:
        loai_2 = LoaiSP(ma_loai_sp="LSP2", ten_loai_sp="Thiết bị công nghệ")
        sp_a = SanPham(
            ma_sp="SPA",
            ten_sp="Ghế công thái học",
            ma_loai_sp="REF21",
            ma_ncc="REF21",
            don_gia=Decimal("100000"),
            ton_kho=10,
        )
        sp_b = SanPham(
            ma_sp="SPB",
            ten_sp="Chuột không dây",
            ma_loai_sp="LSP2",
            ma_ncc="REF21",
            don_gia=Decimal("50000"),
            ton_kho=20,
        )
        db.add_all([loai_2, sp_a, sp_b])
        db.flush()

        dh1 = DonHang(
            ma_dh="DH_BC_1",
            ngay_dh=datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("250000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh1.chi_tiet = [
            ChiTietDonHang(ma_sp="SPA", so_luong=2, don_gia=Decimal("100000")),
            ChiTietDonHang(ma_sp="SPB", so_luong=1, don_gia=Decimal("50000")),
        ]

        dh2 = DonHang(
            ma_dh="DH_BC_2",
            ngay_dh=datetime(2026, 2, 10, 12, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("150000"),
            ma_nv="NVSTAFF2",
            trang_thai="COMPLETED",
        )
        dh2.chi_tiet = [ChiTietDonHang(ma_sp="SPB", so_luong=3, don_gia=Decimal("50000"))]

        dh3 = DonHang(
            ma_dh="DH_BC_3",
            ngay_dh=datetime(2026, 2, 12, 8, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("500000"),
            ma_nv="NVSTAFF",
            trang_thai="CANCELLED",
            ngay_huy=datetime(2026, 2, 12, 9, 0, tzinfo=timezone.utc),
        )
        dh3.chi_tiet = [ChiTietDonHang(ma_sp="SPA", so_luong=5, don_gia=Decimal("100000"))]

        db.add_all([dh1, dh2, dh3])
        db.commit()

    return client, dang_nhap(client, "admin"), dang_nhap(client, "staff")


def test_phan_quyen_va_khoang_ngay_bao_cao(du_lieu_bao_cao):
    """Kiểm tra 401/403 và từ chối tu_ngay > den_ngay trên các API báo cáo kinh doanh."""
    client, admin, staff = du_lieu_bao_cao
    for url in [
        "/api/reports/revenue",
        "/api/reports/employees",
        "/api/reports/top-products",
        "/api/reports/categories",
    ]:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=staff).status_code == 403
        assert (
            client.get(
                url, headers=admin, params={"tu_ngay": "2026-03-01", "den_ngay": "2026-02-01"}
            ).status_code
            == 400
        )


def test_bao_cao_doanh_thu(du_lieu_bao_cao):
    """Kiểm tra tổng doanh thu, loại trừ đơn đã hủy và nhóm theo tháng/ngày."""
    client, admin, _ = du_lieu_bao_cao

    res = client.get("/api/reports/revenue", headers=admin, params={"nhom_theo": "month"})
    assert res.status_code == 200
    kq = res.json()
    assert kq["tong_doanh_thu"] == 400000
    assert kq["so_don_hoan_thanh"] == 2
    assert kq["so_don_da_huy"] == 1
    assert kq["gia_tri_trung_binh_don"] == 200000
    assert kq["chi_tiet_theo_ky"] == [
        {"ky": "2026-01", "so_don_hoan_thanh": 1, "doanh_thu": 250000},
        {"ky": "2026-02", "so_don_hoan_thanh": 1, "doanh_thu": 150000},
    ]

    res_t2 = client.get(
        "/api/reports/revenue",
        headers=admin,
        params={"tu_ngay": "2026-02-01", "den_ngay": "2026-02-28", "nhom_theo": "day"},
    )
    assert res_t2.status_code == 200
    kq_t2 = res_t2.json()
    assert kq_t2["tong_doanh_thu"] == 150000
    assert kq_t2["so_don_hoan_thanh"] == 1
    assert kq_t2["so_don_da_huy"] == 1
    assert kq_t2["chi_tiet_theo_ky"] == [
        {"ky": "2026-02-10", "so_don_hoan_thanh": 1, "doanh_thu": 150000}
    ]


def test_hieu_suat_nhan_vien_san_pham_va_loai(du_lieu_bao_cao):
    """Kiểm tra xếp hạng hiệu suất nhân viên, top sản phẩm bán chạy và doanh thu theo loại SP."""
    client, admin, _ = du_lieu_bao_cao

    nv = client.get("/api/reports/employees", headers=admin).json()
    assert [(x["ma_nv"], x["so_don_hoan_thanh"], x["tong_doanh_thu"]) for x in nv] == [
        ("NVSTAFF", 1, 250000),
        ("NVSTAFF2", 1, 150000),
        ("NVADMIN", 0, 0),
    ]

    sp_dt = client.get(
        "/api/reports/top-products",
        headers=admin,
        params={"sap_xep_theo": "doanh_thu", "gioi_han": 5},
    ).json()
    assert [(x["ma_sp"], x["tong_so_luong_ban"], x["tong_doanh_thu"]) for x in sp_dt] == [
        ("SPB", 4, 200000),
        ("SPA", 2, 200000),
    ]

    loai = client.get("/api/reports/categories", headers=admin).json()
    assert [
        (x["ma_loai_sp"], x["so_don_hang"], x["tong_so_luong_ban"], x["tong_doanh_thu"])
        for x in loai
    ] == [
        ("LSP2", 2, 4, 200000),
        ("REF21", 1, 2, 200000),
    ]


def test_them_san_pham_moi_khong_lam_mat_bao_cao_qua_khu(client):
    """Thêm sản phẩm sau kỳ hoặc giữa kỳ không làm lỗi báo cáo quá khứ; đồng nhất JSON, thẻ kho và Excel."""
    admin = dang_nhap(client, "admin")

    t_25 = datetime(2026, 12, 25, 2, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        sp21 = db.get(SanPham, "SP21")
        sp21.ton_kho = 20
        db.add(
            LichSuKho(
                ma_sp="SP21",
                thoi_gian=t_25,
                ma_nv=None,
                loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
                so_luong_thay_doi=20,
                ton_truoc=0,
                ton_sau=20,
                ghi_chu="Tồn đầu Superstore 25/12",
            )
        )
        db.commit()

    r_25_truoc = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2026-12-25", "den_ngay": "2026-12-25", "nguong_ton_thap": 15},
    )
    assert r_25_truoc.status_code == 200, r_25_truoc.text
    assert r_25_truoc.json()["xuat_nhap_ton"][0]["ton_dau"] == 20
    assert r_25_truoc.json()["xuat_nhap_ton"][0]["nhap"] == 0
    assert r_25_truoc.json()["xuat_nhap_ton"][0]["ton_cuoi"] == 20

    assert (
        client.get(
            "/api/reports/inventory",
            headers=admin,
            params={"tu_ngay": "2026-12-24", "den_ngay": "2026-12-24"},
        ).status_code
        == 400
    )

    assert (
        client.post(
            "/api/products",
            headers=admin,
            json={
                "ma_sp": "NEW-26",
                "ten_sp": "Sản phẩm mới 26/12",
                "ma_loai_sp": "REF21",
                "ma_ncc": "REF21",
                "don_gia": 100000,
                "ton_kho": 10,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/products",
            headers=admin,
            json={
                "ma_sp": "NEW-ZERO",
                "ten_sp": "Sản phẩm mới tồn 0",
                "ma_loai_sp": "REF21",
                "ma_ncc": "REF21",
                "don_gia": 50000,
                "ton_kho": 0,
            },
        ).status_code
        == 201
    )
    t_26 = datetime(2026, 12, 26, 3, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        for ma in ("NEW-26", "NEW-ZERO"):
            gd = db.scalar(select(LichSuKho).where(LichSuKho.ma_sp == ma))
            gd.thoi_gian = t_26
        db.commit()

    r_25_sau = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2026-12-25", "den_ngay": "2026-12-25", "nguong_ton_thap": 15},
    )
    assert r_25_sau.status_code == 200, r_25_sau.text
    assert [d["ma_sp"] for d in r_25_sau.json()["xuat_nhap_ton"]] == ["SP21"]
    assert [d["ma_sp"] for d in r_25_sau.json()["hang_duoi_nguong"]] == []

    r_giua_ky = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2026-12-25", "den_ngay": "2026-12-27", "ma_sp": "NEW-26,NEW-ZERO"},
    )
    assert r_giua_ky.status_code == 200, r_giua_ky.text
    xnt_map = {d["ma_sp"]: d for d in r_giua_ky.json()["xuat_nhap_ton"]}
    assert (xnt_map["NEW-26"]["ton_dau"], xnt_map["NEW-26"]["nhap"], xnt_map["NEW-26"]["ton_cuoi"]) == (0, 10, 10)
    assert (xnt_map["NEW-ZERO"]["ton_dau"], xnt_map["NEW-ZERO"]["nhap"], xnt_map["NEW-ZERO"]["ton_cuoi"]) == (0, 0, 0)

    t_26_nhap = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)
    t_26_ban = datetime(2026, 12, 26, 5, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        sp_new = db.get(SanPham, "NEW-26")
        sp_new.ton_kho = 12
        db.add(
            LichSuKho(
                ma_sp="NEW-26",
                thoi_gian=t_26_nhap,
                ma_nv="NVADMIN",
                loai_giao_dich=LoaiGiaoDichKho.NHAP_THU_CONG.value,
                so_luong_thay_doi=5,
                ton_truoc=10,
                ton_sau=15,
                ghi_chu="Nhập 5",
            )
        )
        db.add(
            LichSuKho(
                ma_sp="NEW-26",
                thoi_gian=t_26_ban,
                ma_nv="NVSTAFF",
                loai_giao_dich=LoaiGiaoDichKho.BAN_HANG.value,
                so_luong_thay_doi=-3,
                ton_truoc=15,
                ton_sau=12,
                ghi_chu="Bán 3",
            )
        )
        db.commit()

    params_loc = {"tu_ngay": "2026-12-25", "den_ngay": "2026-12-27", "ma_sp": "NEW-26"}
    dong_new = client.get("/api/reports/inventory", headers=admin, params=params_loc).json()["xuat_nhap_ton"][0]
    assert (dong_new["ton_dau"], dong_new["nhap"], dong_new["xuat_ban"], dong_new["ton_cuoi"]) == (0, 15, 3, 12)

    card = client.get(
        "/api/inventory/products/NEW-26/card",
        headers=admin,
        params={"tu_ngay": "2026-12-25", "den_ngay": "2026-12-27"},
    ).json()
    assert (card["ton_dau_ky"], card["tong_nhap"], card["tong_xuat_ban"], card["ton_cuoi_ky"]) == (0, 15, 3, 12)

    r_xlsx = client.get("/api/reports/export/inventory", headers=admin, params=params_loc)
    assert r_xlsx.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content), data_only=True)
    ws = wb["Xuất nhập tồn"]
    assert [ws.cell(6, c).value for c in (2, 5, 6, 7, 10)] == ["NEW-26", 0, 15, 3, 12]

    with SessionLocal() as db:
        db.add(
            SanPham(
                ma_sp="SP-NO-HIST",
                ten_sp="SP thiếu lịch sử",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("10000"),
                ton_kho=7,
            )
        )
        db.commit()
    assert (
        client.get(
            "/api/reports/inventory",
            headers=admin,
            params={"tu_ngay": "2026-12-25", "den_ngay": "2026-12-27"},
        ).status_code
        == 409
    )


def test_mui_gio_nghiep_vu_asia_ho_chi_minh(client):
    """Kiểm tra ranh giới ngày/tháng/năm theo Asia/Ho_Chi_Minh khớp giữa JSON, Excel và báo cáo kho."""
    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        sp21 = db.get(SanPham, "SP21")
        sp21.ton_kho = 55
        db.add(
            LichSuKho(
                ma_sp="SP21",
                thoi_gian=datetime(2024, 12, 31, 17, 0, tzinfo=timezone.utc),
                ma_nv=None,
                loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
                so_luong_thay_doi=50,
                ton_truoc=0,
                ton_sau=50,
            )
        )
        db.add(
            LichSuKho(
                ma_sp="SP21",
                thoi_gian=datetime(2025, 1, 1, 18, 30, tzinfo=timezone.utc),
                ma_nv="NVADMIN",
                loai_giao_dich=LoaiGiaoDichKho.NHAP_THU_CONG.value,
                so_luong_thay_doi=5,
                ton_truoc=50,
                ton_sau=55,
            )
        )
        cac_don = [
            ("DH-TZ-1", datetime(2025, 1, 1, 18, 30, 0, tzinfo=timezone.utc), Decimal("100000")),
            ("DH-TZ-2", datetime(2025, 1, 31, 17, 0, 0, tzinfo=timezone.utc), Decimal("200000")),
            ("DH-TZ-3", datetime(2025, 2, 1, 16, 59, 59, tzinfo=timezone.utc), Decimal("300000")),
            ("DH-TZ-4", datetime(2025, 12, 31, 17, 30, 0, tzinfo=timezone.utc), Decimal("400000")),
        ]
        for ma, ts, tien in cac_don:
            dh = DonHang(ma_dh=ma, ngay_dh=ts, thanh_tien=tien, ma_nv="NVSTAFF", trang_thai="COMPLETED")
            dh.chi_tiet = [ChiTietDonHang(ma_sp="SP21", so_luong=1, don_gia=tien)]
            db.add(dh)
        db.commit()

    r_0101 = client.get(
        "/api/reports/revenue",
        headers=admin,
        params={"tu_ngay": "2025-01-01", "den_ngay": "2025-01-01", "nhom_theo": "day"},
    ).json()
    assert r_0101["tong_doanh_thu"] == 0 and r_0101["chi_tiet_theo_ky"] == []

    r_0102 = client.get(
        "/api/reports/revenue",
        headers=admin,
        params={"tu_ngay": "2025-01-02", "den_ngay": "2025-01-02", "nhom_theo": "day"},
    ).json()
    assert r_0102["tong_doanh_thu"] == 100000
    assert r_0102["chi_tiet_theo_ky"] == [{"ky": "2025-01-02", "so_don_hoan_thanh": 1, "doanh_thu": 100000}]

    r_0201 = client.get(
        "/api/reports/revenue",
        headers=admin,
        params={"tu_ngay": "2025-02-01", "den_ngay": "2025-02-01", "nhom_theo": "day"},
    ).json()
    assert r_0201["tong_doanh_thu"] == 500000
    assert r_0201["chi_tiet_theo_ky"] == [{"ky": "2025-02-01", "so_don_hoan_thanh": 2, "doanh_thu": 500000}]

    r_nam = client.get("/api/reports/revenue", headers=admin, params={"nhom_theo": "year"}).json()
    assert r_nam["chi_tiet_theo_ky"] == [
        {"ky": "2025", "so_don_hoan_thanh": 3, "doanh_thu": 600000},
        {"ky": "2026", "so_don_hoan_thanh": 1, "doanh_thu": 400000},
    ]

    wb = openpyxl.load_workbook(
        io.BytesIO(client.get("/api/reports/export/business", headers=admin).content), data_only=True
    )
    ws_ngay = wb["Doanh thu theo ngày"]
    assert [(ws_ngay.cell(r, 2).value, ws_ngay.cell(r, 4).value) for r in (6, 7, 8)] == [
        ("2025-01-02", 100000),
        ("2025-02-01", 500000),
        ("2026-01-01", 400000),
    ]

    r_kho_01 = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2025-01-01", "den_ngay": "2025-01-01"},
    ).json()
    assert (
        r_kho_01["xuat_nhap_ton"][0]["ton_dau"],
        r_kho_01["xuat_nhap_ton"][0]["nhap"],
        r_kho_01["xuat_nhap_ton"][0]["ton_cuoi"],
    ) == (50, 0, 50)

    r_kho_02 = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2025-01-02", "den_ngay": "2025-01-02"},
    ).json()
    assert (
        r_kho_02["xuat_nhap_ton"][0]["ton_dau"],
        r_kho_02["xuat_nhap_ton"][0]["nhap"],
        r_kho_02["xuat_nhap_ton"][0]["ton_cuoi"],
    ) == (50, 5, 55)


@pytest.mark.skipif(not SOCKET_PG, reason="Cần PostgreSQL để kiểm tra độc lập với session timezone")
def test_bao_cao_doc_lap_voi_session_timezone_postgresql(client):
    """Kết quả báo cáo phải giống hệt nhau bất kể PostgreSQL session timezone là UTC, VN hay New York."""
    with SessionLocal() as db:
        dh = DonHang(
            ma_dh="DH-PG-TZ",
            ngay_dh=datetime(2025, 1, 1, 18, 30, tzinfo=timezone.utc),
            thanh_tien=Decimal("150000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh.chi_tiet = [ChiTietDonHang(ma_sp="SP21", so_luong=1, don_gia=Decimal("150000"))]
        db.add(dh)
        db.commit()

    with SessionLocal() as db:
        db.execute(text("SET TIME ZONE 'UTC'"))
        kq_utc = DichVuBaoCao(db).thong_ke_doanh_thu(nhom_theo="day").model_dump()
        db.execute(text("SET TIME ZONE 'Asia/Ho_Chi_Minh'"))
        kq_vn = DichVuBaoCao(db).thong_ke_doanh_thu(nhom_theo="day").model_dump()
        db.execute(text("SET TIME ZONE 'America/New_York'"))
        kq_ny = DichVuBaoCao(db).thong_ke_doanh_thu(nhom_theo="day").model_dump()

    assert kq_utc == kq_vn == kq_ny
    assert kq_utc["chi_tiet_theo_ky"] == [{"ky": "2025-01-02", "so_don_hoan_thanh": 1, "doanh_thu": 150000}]


def test_ngay_bien_dac_biet_khong_gay_loi_500(client):
    """Kiểm tra ngày biên 9999-12-31, 0001-01-01, ngày ngược, ngày sai và năm nhuận 2024-02-29 trên mọi API báo cáo."""
    admin = dang_nhap(client, "admin")
    assert client.post("/api/inventory/init-opening-stock", headers=admin).status_code == 200

    endpoints = [
        "/api/reports/revenue",
        "/api/reports/employees",
        "/api/reports/top-products",
        "/api/reports/categories",
        "/api/reports/inventory",
        "/api/reports/export/business",
        "/api/reports/export/inventory",
        "/api/inventory/history",
        "/api/inventory/products/SP21/card",
    ]
    for url in endpoints:
        assert client.get(url, headers=admin, params={"den_ngay": "9999-12-31"}).status_code == 200
        assert client.get(url, headers=admin, params={"tu_ngay": "0001-01-01"}).status_code in (200, 400)
        assert (
            client.get(
                url, headers=admin, params={"tu_ngay": "2026-05-10", "den_ngay": "2026-05-01"}
            ).status_code
            == 400
        )
        assert client.get(url, headers=admin, params={"den_ngay": "2025-02-30"}).status_code == 422
        assert (
            client.get(
                url, headers=admin, params={"tu_ngay": "2024-02-29", "den_ngay": "2024-02-29"}
            ).status_code
            in (200, 400)
        )
        assert client.get(url, headers=admin, params={"tu_ngay": "2026-01-01"}).status_code in (200, 400)
        assert client.get(url, headers=admin, params={"den_ngay": "2027-01-01"}).status_code == 200
        assert client.get(url, headers=admin).status_code == 200
