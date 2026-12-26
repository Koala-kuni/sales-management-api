"""Kiểm thử tích hợp toàn luồng: kịch bản nghiệm thu tổng tồn 41 đối chiếu chéo DB, API và Excel."""

from __future__ import annotations

import io
from decimal import Decimal

import openpyxl

from app.database import SessionLocal
from app.models import KhachHang, SanPham
from tests.helpers.auth import dang_nhap
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx


def test_kich_ban_nghiem_thu_tong_ton_41_day_du(client):
    """Đối chiếu trọn vẹn kịch bản nghiệm thu:
    - OFF-BI-10003350: Tồn đầu 10 -> Nhập Excel 20 -> Bán 6 -> Bán 2 -> Hủy đơn bán 2 -> Tồn cuối 24.
    - TEC-AC-10003063: Tồn đầu 12 -> Nhập Excel 5 -> Tồn cuối 17.
    - Tổng tồn cuối = 41, doanh thu = 900.000 VNĐ.
    """
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")

    with SessionLocal() as db:
        db.add(KhachHang(ma_kh="KH-NT", ho_ten="Khách Nghiệm Thu"))
        db.add(
            SanPham(
                ma_sp="OFF-BI-10003350",
                ten_sp="Bìa còng văn phòng Avery Heavy-Duty",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("150000"),
                ton_kho=10,
            )
        )
        db.add(
            SanPham(
                ma_sp="TEC-AC-10003063",
                ten_sp="Phụ kiện công nghệ Logitech Wireless",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("450000"),
                ton_kho=12,
            )
        )
        db.commit()

    r_init = client.post("/api/inventory/init-opening-stock", headers=admin)
    assert r_init.status_code == 200
    assert r_init.json()["so_san_pham_da_khoi_tao"] == 3

    file_lo01_loi = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [
            ["OFF-BI-10003350", 20, "Nhập lô LO-01"],
            ["TEC-AC-10003063", -5, "Số lượng âm"],
        ],
    )
    r_err = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-01"},
        files={"file": ("lo01_loi.xlsx", file_lo01_loi, MIME_XLSX)},
    )
    assert r_err.status_code == 422
    assert r_err.json()["danh_sach_loi"][0]["dong"] == 3
    assert r_err.json()["danh_sach_loi"][0]["cot"] == "so_luong_nhap"
    assert client.get("/api/products/OFF-BI-10003350", headers=admin).json()["ton_kho"] == 10
    assert client.get("/api/products/TEC-AC-10003063", headers=admin).json()["ton_kho"] == 12

    file_lo01_ok = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [
            ["OFF-BI-10003350", 20, "Nhập lô LO-01"],
            ["TEC-AC-10003063", 5, "Nhập lô LO-01"],
        ],
    )
    r_prev = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-01"},
        files={"file": ("lo01_ok.xlsx", file_lo01_ok, MIME_XLSX)},
    )
    assert r_prev.status_code == 200
    r_conf = client.post(
        "/api/imports/LO-01/confirm",
        headers=admin,
        json={
            "ma_bam_file": r_prev.json()["ma_bam_file"],
            "ma_phien_preview": r_prev.json()["ma_phien_preview"],
        },
    )
    assert r_conf.status_code == 200
    assert r_conf.json()["trang_thai"] == "CONFIRMED"
    assert len(r_conf.json()["giao_dich_kho"]) == 2

    assert (
        client.post(
            "/api/orders",
            headers=staff,
            json={
                "ma_dh": "DH-01",
                "ma_kh": "KH-NT",
                "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 6}],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/orders",
            headers=staff,
            json={
                "ma_dh": "DH-02",
                "ma_kh": "KH-NT",
                "chi_tiet": [{"ma_sp": "OFF-BI-10003350", "so_luong": 2}],
            },
        ).status_code
        == 201
    )

    assert client.put("/api/orders/DH-02/cancel", headers=admin).status_code == 200
    assert client.put("/api/orders/DH-02/cancel", headers=admin).status_code == 409

    with SessionLocal() as db:
        ton_off = db.get(SanPham, "OFF-BI-10003350").ton_kho
        ton_tec = db.get(SanPham, "TEC-AC-10003063").ton_kho
        assert ton_off == 24 and ton_tec == 17 and ton_off + ton_tec == 41

    card_off = client.get("/api/inventory/products/OFF-BI-10003350/card", headers=admin).json()
    assert (
        card_off["ton_dau_ky"],
        card_off["tong_nhap"],
        card_off["tong_xuat_ban"],
        card_off["tong_hoan_huy"],
        card_off["tong_dieu_chinh"],
        card_off["ton_cuoi_ky"],
        card_off["ton_hien_tai"],
    ) == (10, 20, 8, 2, 0, 24, 24)
    assert [
        (g["loai_giao_dich"], g["so_luong_thay_doi"], g["ton_sau"], g["ma_dh"] or g["ma_lo"])
        for g in card_off["lich_su"]
    ] == [
        ("TON_DAU", 10, 10, None),
        ("NHAP_EXCEL", 20, 30, "LO-01"),
        ("BAN_HANG", -6, 24, "DH-01"),
        ("BAN_HANG", -2, 22, "DH-02"),
        ("HOAN_HUY_DON", 2, 24, "DH-02"),
    ]

    card_tec = client.get("/api/inventory/products/TEC-AC-10003063/card", headers=admin).json()
    assert (
        card_tec["ton_dau_ky"],
        card_tec["tong_nhap"],
        card_tec["ton_cuoi_ky"],
        card_tec["ton_hien_tai"],
    ) == (12, 5, 17, 17)

    params_loc = {"ma_sp": "OFF-BI-10003350,TEC-AC-10003063", "nguong_ton_thap": 20}
    bc_json = client.get("/api/reports/inventory", headers=admin, params=params_loc).json()
    assert bc_json["tong_hop"] == {
        "ton_dau": 22,
        "nhap": 25,
        "xuat_ban": 8,
        "hoan_huy": 2,
        "dieu_chinh": 0,
        "ton_cuoi": 41,
    }

    r_excel_kho = client.get("/api/reports/export/inventory", headers=admin, params=params_loc)
    assert r_excel_kho.status_code == 200 and MIME_XLSX in r_excel_kho.headers["content-type"]
    wb_kho = openpyxl.load_workbook(io.BytesIO(r_excel_kho.content), data_only=True)
    assert wb_kho.sheetnames == ["Xuất nhập tồn", "Nhật ký kho chi tiết", "Hàng dưới ngưỡng tồn kho"]
    ws_xnt = wb_kho["Xuất nhập tồn"]
    assert [ws_xnt.cell(6, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == [
        "OFF-BI-10003350", 10, 20, 8, 2, 0, 24
    ]
    assert [ws_xnt.cell(7, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == [
        "TEC-AC-10003063", 12, 5, 0, 0, 0, 17
    ]
    assert [ws_xnt.cell(8, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == [
        "TỔNG CỘNG", 22, 25, 8, 2, 0, 41
    ]

    ws_nk = wb_kho["Nhật ký kho chi tiết"]
    assert ws_nk.cell(13, 2).value == "TỔNG CỘNG" and ws_nk.cell(13, 3).value == "7 giao dịch"
    ws_thap = wb_kho["Hàng dưới ngưỡng tồn kho"]
    assert ws_thap.cell(6, 2).value == "TEC-AC-10003063" and ws_thap.cell(6, 7).value == 17

    r_excel_kd = client.get("/api/reports/export/business", headers=admin)
    assert r_excel_kd.status_code == 200
    wb_kd = openpyxl.load_workbook(io.BytesIO(r_excel_kd.content), data_only=True)
    ws_tq = wb_kd["Tổng quan"]
    assert ws_tq["B6"].value == 900000 and ws_tq["B7"].value == 1 and ws_tq["B8"].value == 1
