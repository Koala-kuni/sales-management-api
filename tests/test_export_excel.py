"""Kiểm thử xuất báo cáo Excel (.xlsx): kinh doanh 4 sheet, kho 3 sheet và hàng dưới ngưỡng theo tồn cuối kỳ."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from decimal import Decimal

import openpyxl

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang, LichSuKho, LoaiGiaoDichKho, SanPham
from tests.helpers.auth import dang_nhap
from tests.helpers.excel import MIME_XLSX
from tests.helpers.sample_data import tao_san_pham_va_lich_su_qua_khu


def test_phan_quyen_va_kiem_tra_ngay_xuat_bao_cao(client):
    """Kiểm tra 401/403 và ngày không hợp lệ trên API báo cáo kho & xuất Excel."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")

    for url in [
        "/api/reports/inventory",
        "/api/reports/export/business",
        "/api/reports/export/inventory",
    ]:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=staff).status_code == 403
        assert (
            client.get(
                url,
                headers=admin,
                params={"tu_ngay": "2026-05-10", "den_ngay": "2026-05-01"},
            ).status_code
            == 400
        )


def test_chan_bao_cao_kho_khi_thieu_lich_su_va_bao_moc_som_nhat(client):
    """Chặn xuất báo cáo kho khi thiếu lịch sử (409), báo mốc sớm nhất (400) và lấy tồn đầu kỳ trước kỳ."""
    admin = dang_nhap(client, "admin")

    r_thieu = client.get("/api/reports/export/inventory", headers=admin)
    assert r_thieu.status_code == 409
    assert "SP21" in r_thieu.json()["san_pham_thieu_lich_su"]

    with SessionLocal() as db:
        sp = db.get(SanPham, "SP21")
        sp.ton_kho = 20
        db.add(
            LichSuKho(
                ma_sp="SP21",
                thoi_gian=datetime(2026, 6, 10, 8, 0, tzinfo=timezone.utc),
                ma_nv="NVADMIN",
                loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
                so_luong_thay_doi=15,
                ton_truoc=0,
                ton_sau=15,
                ghi_chu="Tồn đầu 10/06",
            )
        )
        db.add(
            LichSuKho(
                ma_sp="SP21",
                thoi_gian=datetime(2026, 6, 12, 9, 0, tzinfo=timezone.utc),
                ma_nv="NVADMIN",
                loai_giao_dich=LoaiGiaoDichKho.NHAP_THU_CONG.value,
                so_luong_thay_doi=5,
                ton_truoc=15,
                ton_sau=20,
                ghi_chu="Nhập 12/06",
            )
        )
        db.commit()

    r_truoc_moc = client.get(
        "/api/reports/export/inventory",
        headers=admin,
        params={"tu_ngay": "2026-06-01", "den_ngay": "2026-06-15"},
    )
    assert r_truoc_moc.status_code == 400
    assert r_truoc_moc.json()["ngay_som_nhat"] == "2026-06-10"
    assert "2026-06-10" in r_truoc_moc.json()["detail"]

    r_ky_sau = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"tu_ngay": "2026-06-12", "den_ngay": "2026-06-15", "ma_sp": "SP21"},
    )
    assert r_ky_sau.status_code == 200
    dong = r_ky_sau.json()["xuat_nhap_ton"][0]
    assert (dong["ton_dau"], dong["nhap"], dong["ton_cuoi"]) == (15, 5, 20)


def test_doi_chieu_bao_cao_kinh_doanh_excel_voi_json(client):
    """Đối chiếu từng sheet của file báo cáo kinh doanh Excel với số liệu từ API JSON."""
    admin = dang_nhap(client, "admin")

    with SessionLocal() as db:
        sp1 = SanPham(
            ma_sp="KD-01",
            ten_sp="Ghế công thái học",
            ma_loai_sp="REF21",
            ma_ncc="REF21",
            don_gia=Decimal("200000"),
            ton_kho=20,
        )
        db.add(sp1)
        db.flush()

        dh1 = DonHang(
            ma_dh="DH-KD-1",
            ngay_dh=datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("400000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh1.chi_tiet = [ChiTietDonHang(ma_sp="KD-01", so_luong=2, don_gia=Decimal("200000"))]

        dh2 = DonHang(
            ma_dh="DH-KD-2",
            ngay_dh=datetime(2026, 3, 11, 14, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("200000"),
            ma_nv="NVSTAFF2",
            trang_thai="COMPLETED",
        )
        dh2.chi_tiet = [ChiTietDonHang(ma_sp="KD-01", so_luong=1, don_gia=Decimal("200000"))]

        dh_huy = DonHang(
            ma_dh="DH-KD-HUY",
            ngay_dh=datetime(2026, 3, 11, 15, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("1000000"),
            ma_nv="NVSTAFF",
            trang_thai="CANCELLED",
            ngay_huy=datetime(2026, 3, 11, 16, 0, tzinfo=timezone.utc),
        )
        dh_huy.chi_tiet = [ChiTietDonHang(ma_sp="KD-01", so_luong=5, don_gia=Decimal("200000"))]

        db.add_all([dh1, dh2, dh_huy])
        db.commit()

    params = {"tu_ngay": "2026-03-01", "den_ngay": "2026-03-31"}
    json_dt = client.get(
        "/api/reports/revenue", headers=admin, params=params | {"nhom_theo": "day"}
    ).json()
    json_top = client.get("/api/reports/top-products", headers=admin, params=params).json()
    json_nv = client.get("/api/reports/employees", headers=admin, params=params).json()

    r_xlsx = client.get("/api/reports/export/business", headers=admin, params=params)
    assert r_xlsx.status_code == 200
    assert MIME_XLSX in r_xlsx.headers["content-type"]

    wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content), data_only=True)
    assert wb.sheetnames == [
        "Tổng quan",
        "Doanh thu theo ngày",
        "Sản phẩm bán chạy",
        "Hiệu suất nhân viên",
    ]

    ws_tq = wb["Tổng quan"]
    assert ws_tq["B6"].value == json_dt["tong_doanh_thu"] == 600000
    assert ws_tq["B7"].value == json_dt["so_don_hoan_thanh"] == 2
    assert ws_tq["B8"].value == json_dt["so_don_da_huy"] == 1
    assert ws_tq["B9"].value == json_dt["gia_tri_trung_binh_don"] == 300000

    ws_ngay = wb["Doanh thu theo ngày"]
    assert ws_ngay.freeze_panes == "A6"
    assert ws_ngay.auto_filter.ref is not None
    assert ws_ngay["B6"].value == "2026-03-10" and ws_ngay["D6"].value == 400000
    assert ws_ngay["B7"].value == "2026-03-11" and ws_ngay["D7"].value == 200000
    assert ws_ngay["B8"].value == "TỔNG CỘNG" and ws_ngay["D8"].value == 600000

    ws_sp = wb["Sản phẩm bán chạy"]
    assert ws_sp["B6"].value == json_top[0]["ma_sp"] == "KD-01"
    assert ws_sp["E6"].value == json_top[0]["tong_so_luong_ban"] == 3
    assert ws_sp["F6"].value == json_top[0]["tong_doanh_thu"] == 600000

    ws_nv = wb["Hiệu suất nhân viên"]
    ds_nv_excel = [
        (ws_nv.cell(row=r, column=1).value, ws_nv.cell(row=r, column=6).value)
        for r in range(6, 6 + len(json_nv))
    ]
    assert ds_nv_excel == [(x["ma_nv"], x["tong_doanh_thu"]) for x in json_nv]


def test_hang_duoi_nguong_theo_ton_cuoi_ky_json_va_excel(client):
    """Danh sách hàng dưới ngưỡng trong báo cáo kho dùng tồn cuối kỳ, khớp giữa JSON và Excel, không sửa DB."""
    admin = dang_nhap(client, "admin")
    tao_san_pham_va_lich_su_qua_khu()

    params = {
        "tu_ngay": "2026-12-01",
        "den_ngay": "2026-12-01",
        "ma_sp": "SP_A,SP_B,SP_C,SP_D",
        "nguong_ton_thap": 10,
    }

    r_json = client.get("/api/reports/inventory", headers=admin, params=params)
    assert r_json.status_code == 200, r_json.text
    bc = r_json.json()
    assert {d["ma_sp"]: d["ton_cuoi"] for d in bc["xuat_nhap_ton"]} == {
        "SP_A": 5,
        "SP_B": 25,
        "SP_C": 10,
        "SP_D": 3,
    }
    assert [(sp["ma_sp"], sp["ton_kho"]) for sp in bc["hang_duoi_nguong"]] == [
        ("SP_D", 3),
        ("SP_A", 5),
        ("SP_C", 10),
    ]

    r_xlsx = client.get("/api/reports/export/inventory", headers=admin, params=params)
    assert r_xlsx.status_code == 200, r_xlsx.text
    wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content), data_only=True)
    ws_thap = wb["Hàng dưới ngưỡng tồn kho"]
    assert [
        (ws_thap.cell(row=r, column=2).value, ws_thap.cell(row=r, column=7).value)
        for r in range(6, 9)
    ] == [("SP_D", 3), ("SP_A", 5), ("SP_C", 10)]
    assert ws_thap.cell(row=9, column=2).value == "TỔNG CỘNG"
    assert ws_thap.cell(row=9, column=3).value == "3 sản phẩm dưới ngưỡng"
    assert ws_thap.cell(row=9, column=7).value == 18

    r_mac_dinh = client.get(
        "/api/reports/inventory",
        headers=admin,
        params={"ma_sp": "SP_A,SP_B,SP_C,SP_D", "nguong_ton_thap": 10},
    )
    assert [(sp["ma_sp"], sp["ton_kho"]) for sp in r_mac_dinh.json()["hang_duoi_nguong"]] == [("SP_B", 5)]

    r_low = client.get("/api/reports/low-stock", headers=admin, params={"nguong": 10})
    assert [(sp["ma_sp"], sp["ton_kho"]) for sp in r_low.json()] == [("SP21", 0), ("SP_B", 5)]

    with SessionLocal() as db:
        assert db.get(SanPham, "SP_A").ton_kho == 25
        assert db.get(SanPham, "SP_B").ton_kho == 5
        assert db.get(SanPham, "SP_C").ton_kho == 17
        assert db.get(SanPham, "SP_D").ton_kho == 33


def test_tong_don_hang_theo_loai_khong_dem_trung_trong_excel(client):
    """Đơn hàng gồm sản phẩm thuộc 2 loại không bị cộng trùng ở dòng TỔNG CỘNG sheet Tổng quan."""
    from app.models import LoaiSP

    admin = dang_nhap(client, "admin")
    with SessionLocal() as db:
        loai_2 = LoaiSP(ma_loai_sp="LSP_EXCEL_2", ten_loai_sp="Loại thứ hai")
        sp_2 = SanPham(
            ma_sp="SP-EX-2",
            ten_sp="Sản phẩm loại 2",
            ma_loai_sp="LSP_EXCEL_2",
            ma_ncc="REF21",
            don_gia=Decimal("100000"),
            ton_kho=10,
        )
        db.add_all([loai_2, sp_2])
        db.flush()

        # 1 đơn hàng chứa cả SP21 (REF21) và SP-EX-2 (LSP_EXCEL_2)
        dh = DonHang(
            ma_dh="DH-MULTI-CAT",
            ngay_dh=datetime(2026, 4, 10, 8, 0, tzinfo=timezone.utc),
            thanh_tien=Decimal("150000"),
            ma_nv="NVSTAFF",
            trang_thai="COMPLETED",
        )
        dh.chi_tiet = [
            ChiTietDonHang(ma_sp="SP21", so_luong=1, don_gia=Decimal("50000")),
            ChiTietDonHang(ma_sp="SP-EX-2", so_luong=1, don_gia=Decimal("100000")),
        ]
        db.add(dh)
        db.commit()

    r_xlsx = client.get(
        "/api/reports/export/business",
        headers=admin,
        params={"tu_ngay": "2026-04-01", "den_ngay": "2026-04-30"},
    )
    assert r_xlsx.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content), data_only=True)
    ws_tq = wb["Tổng quan"]

    # KPI tổng quan: 1 đơn hoàn thành
    assert ws_tq["B7"].value == 1
    # Tìm dòng TỔNG CỘNG của bảng phân bổ loại SP -> cột 3 (Số đơn hàng) phải là 1, không phải 2
    dong_tong = next(
        r for r in range(10, ws_tq.max_row + 1) if ws_tq.cell(row=r, column=1).value == "TỔNG CỘNG"
    )
    assert ws_tq.cell(row=dong_tong, column=3).value == 1
    assert ws_tq.cell(row=dong_tong, column=4).value == 2
    assert ws_tq.cell(row=dong_tong, column=5).value == 150000

