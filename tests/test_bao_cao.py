"""Kiểm thử tự động cho bộ API Báo cáo & Thống kê (/api/reports/*)."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, LoaiSP, SanPham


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

        # Đơn 1 (COMPLETED - tháng 1/2026 - NVSTAFF): 2*100k + 1*50k = 250k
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

        # Đơn 2 (COMPLETED - tháng 2/2026 - NVSTAFF2): 3*50k = 150k
        dh2 = DonHang(
            ma_dh="DH_BC_2",
            ngay_dh=datetime(2026, 2, 10, 12, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("150000"),
            ma_nv="NVSTAFF2",
            trang_thai="COMPLETED",
        )
        dh2.chi_tiet = [
            ChiTietDonHang(ma_sp="SPB", so_luong=3, don_gia=Decimal("50000")),
        ]

        # Đơn 3 (CANCELLED - tháng 2/2026 - NVSTAFF): 500k (không được tính vào doanh thu)
        dh3 = DonHang(
            ma_dh="DH_BC_3",
            ngay_dh=datetime(2026, 2, 12, 8, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("500000"),
            ma_nv="NVSTAFF",
            trang_thai="CANCELLED",
            ngay_huy=datetime(2026, 2, 12, 9, 0, tzinfo=timezone.utc),
        )
        dh3.chi_tiet = [
            ChiTietDonHang(ma_sp="SPA", so_luong=5, don_gia=Decimal("100000")),
        ]

        db.add_all([dh1, dh2, dh3])
        db.commit()

    def lay_header(ten: str) -> dict[str, str]:
        res = client.post(
            "/api/auth/login",
            json={"ten_dang_nhap": f"{ten}_demo", "mat_khau": "Demo21@local"},
        )
        assert res.status_code == 200
        return {"Authorization": "Bearer " + res.json()["access_token"]}

    return client, lay_header("admin"), lay_header("staff")


def test_phan_quyen_va_khoang_ngay_bao_cao(du_lieu_bao_cao):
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
                url,
                headers=admin,
                params={"tu_ngay": "2026-03-01", "den_ngay": "2026-02-01"},
            ).status_code
            == 400
        )


def test_bao_cao_doanh_thu(du_lieu_bao_cao):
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

    # Lọc riêng tháng 2/2026 và nhóm theo ngày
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
    client, admin, _ = du_lieu_bao_cao

    # 1. Hiệu suất nhân viên (gồm cả NVADMIN chưa có đơn -> 0 VNĐ)
    nv = client.get("/api/reports/employees", headers=admin).json()
    assert [(x["ma_nv"], x["so_don_hoan_thanh"], x["tong_doanh_thu"]) for x in nv] == [
        ("NVSTAFF", 1, 250000),
        ("NVSTAFF2", 1, 150000),
        ("NVADMIN", 0, 0),
    ]

    # 2. Top sản phẩm theo doanh thu (SPA = SPB = 200k -> xếp theo SL bán: SPB 4 > SPA 2)
    sp_dt = client.get(
        "/api/reports/top-products",
        headers=admin,
        params={"sap_xep_theo": "doanh_thu", "gioi_han": 5},
    ).json()
    assert [(x["ma_sp"], x["tong_so_luong_ban"], x["tong_doanh_thu"]) for x in sp_dt] == [
        ("SPB", 4, 200000),
        ("SPA", 2, 200000),
    ]

    # 3. Doanh thu theo loại sản phẩm
    loai = client.get("/api/reports/categories", headers=admin).json()
    assert [
        (x["ma_loai_sp"], x["so_don_hang"], x["tong_so_luong_ban"], x["tong_doanh_thu"])
        for x in loai
    ] == [
        ("LSP2", 2, 4, 200000),
        ("REF21", 1, 2, 200000),
    ]