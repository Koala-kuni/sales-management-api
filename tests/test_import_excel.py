"""Kiểm thử nhập dữ liệu từ Excel (.xlsx): tạo SP, nhập kho, mã phiên preview, kiểu dữ liệu, cột thừa và công thức."""

from __future__ import annotations

import io
from datetime import date, datetime, time
from unittest.mock import patch

import openpyxl
import pytest
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.database import SessionLocal
from app.models import LichSuKho, LoImport, SanPham
from app.services import import_excel as import_excel_service
from app.services.kho import DichVuKho
from scripts import seed_demo
from tests.helpers.auth import dang_nhap
from tests.helpers.database import THU_MUC_GOC
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx


def test_phan_quyen_va_tai_file_mau_excel(client):
    """Kiểm tra phân quyền 401/403 và tải 2 file Excel mẫu chuẩn đọc được bằng openpyxl."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")

    assert client.get("/api/imports/templates/products").status_code == 401
    assert client.get("/api/imports/templates/products", headers=staff).status_code == 403
    assert client.get("/api/imports", headers=staff).status_code == 403

    for loai, cot_ky_vong in [
        ("products", ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"]),
        ("restock", ["ma_sp", "so_luong_nhap", "ghi_chu"]),
    ]:
        res = client.get(f"/api/imports/templates/{loai}", headers=admin)
        assert res.status_code == 200
        assert MIME_XLSX in res.headers["content-type"]
        wb = openpyxl.load_workbook(io.BytesIO(res.content))
        assert len(wb.sheetnames) == 2
        assert [cell.value for cell in wb.worksheets[0][1]] == cot_ky_vong


def test_kiem_tra_dinh_dang_cau_truc_va_gioi_han_file(client):
    """Kiểm tra sai đuôi file, file hỏng, file rỗng, vượt dung lượng, vượt số dòng, sai cấu trúc cột."""
    admin = dang_nhap(client, "admin")

    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("du_lieu.csv", b"ma_sp,so_luong_nhap\nSP21,5\n", "text/csv")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("hong.xlsx", b"not-a-valid-zip", MIME_XLSX)},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("rong.xlsx", b"", MIME_XLSX)},
        ).status_code
        == 400
    )

    file_ok = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP21", 5]])
    with patch.object(import_excel_service, "KICH_THUOC_FILE_TOI_DA_BYTES", 100):
        assert (
            client.post(
                "/api/imports/restock/preview",
                headers=admin,
                files={"file": ("qua_lon.xlsx", file_ok, MIME_XLSX)},
            ).status_code
            == 400
        )

    file_nhieu_dong = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap"], [["SP21", 1], ["SP21", 2], ["SP21", 3]]
    )
    with patch.object(import_excel_service, "SO_DONG_TOI_DA", 2):
        assert (
            client.post(
                "/api/imports/restock/preview",
                headers=admin,
                files={"file": ("nhieu_dong.xlsx", file_nhieu_dong, MIME_XLSX)},
            ).status_code
            == 400
        )

    file_sai_cot = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [["SP-M1", "Bàn", "REF21", "REF21", 100000, 5]],
    )
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("nham_mau.xlsx", file_sai_cot, MIME_XLSX)},
        ).status_code
        == 422
    )

    file_khong_dong = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [])
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("khong_du_lieu.xlsx", file_khong_dong, MIME_XLSX)},
        ).status_code
        == 422
    )


def test_import_san_pham_moi_loi_preview_va_xac_nhan(client):
    """Kiểm thử báo lỗi chi tiết dòng/cột, preview không đổi DB, confirm tạo SP + TON_DAU, chống nhập trùng."""
    admin = dang_nhap(client, "admin")

    file_loi = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [
            ["SP21", "Trùng mã DB", "REF21", "REF21", 50000, 2],
            ["NEW-01", "Lặp mã lần 1", "SAI_LOAI", "REF21", -100, 5],
            ["NEW-01", "Lặp mã lần 2", "REF21", "SAI_NCC", 12.5, -1],
            ["", "", "REF21", "REF21", True, "abc"],
        ],
    )
    r_err = client.post(
        "/api/imports/products/preview",
        headers=admin,
        data={"ma_lo": "LO-SP-TEST"},
        files={"file": ("sp_loi.xlsx", file_loi, MIME_XLSX)},
    )
    assert r_err.status_code == 422
    kq_err = r_err.json()
    assert kq_err["trang_thai"] == "INVALID" and kq_err["so_dong_loi"] == 4
    cac_cap = {(e["dong"], e["cot"]) for e in kq_err["danh_sach_loi"]}
    for cap in [
        (2, "ma_sp"),
        (3, "ma_loai_sp"),
        (3, "don_gia"),
        (4, "ma_sp"),
        (4, "ma_ncc"),
        (4, "don_gia"),
        (4, "ton_dau"),
        (5, "ma_sp"),
        (5, "ten_sp"),
        (5, "don_gia"),
        (5, "ton_dau"),
    ]:
        assert cap in cac_cap

    assert (
        client.post(
            "/api/imports/LO-SP-TEST/confirm",
            headers=admin,
            json={"ma_bam_file": "0" * 64, "ma_phien_preview": "00000000-0000-0000-0000-000000000000"},
        ).status_code
        == 409
    )

    file_ok = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [
            ["SP-EX-01", "Bàn gỗ sồi Excel", "REF21", "REF21", 1500000, 10],
            ["SP-EX-02", "Ghế lưới Excel", "REF21", "REF21", 850000, 0],
        ],
    )
    r_prev = client.post(
        "/api/imports/products/preview",
        headers=admin,
        data={"ma_lo": "LO-SP-TEST"},
        files={"file": ("sp_ok.xlsx", file_ok, MIME_XLSX)},
    )
    assert r_prev.status_code == 200
    prev = r_prev.json()
    assert prev["trang_thai"] == "PREVIEW" and prev["so_dong_hop_le"] == 2
    assert client.get("/api/products/SP-EX-01", headers=admin).status_code == 404

    assert (
        client.post(
            "/api/imports/LO-SP-TEST/confirm",
            headers=admin,
            json={"ma_bam_file": "a" * 64, "ma_phien_preview": prev["ma_phien_preview"]},
        ).status_code
        == 409
    )

    r_conf = client.post(
        "/api/imports/LO-SP-TEST/confirm",
        headers=admin,
        json={"ma_bam_file": prev["ma_bam_file"], "ma_phien_preview": prev["ma_phien_preview"]},
    )
    assert r_conf.status_code == 200
    conf = r_conf.json()
    assert conf["trang_thai"] == "CONFIRMED"
    assert len(conf["ket_qua_thuc_thi"]) == 2 and len(conf["giao_dich_kho"]) == 2
    assert all(gd["loai_giao_dich"] == "TON_DAU" and gd["ma_lo"] == "LO-SP-TEST" for gd in conf["giao_dich_kho"])

    assert (
        client.post(
            "/api/imports/LO-SP-TEST/confirm",
            headers=admin,
            json={"ma_bam_file": prev["ma_bam_file"], "ma_phien_preview": prev["ma_phien_preview"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/imports/products/preview",
            headers=admin,
            data={"ma_lo": "LO-SP-TEST"},
            files={"file": ("sp_ok.xlsx", file_ok, MIME_XLSX)},
        ).status_code
        == 409
    )


def test_import_nhap_them_hang_thay_doi_ton_sau_preview_va_rollback(client):
    """Kiểm thử dòng lỗi giữ nguyên tồn, phát hiện tồn thay đổi sau preview (409) và rollback toàn lô khi lỗi giữa chừng."""
    admin = dang_nhap(client, "admin")
    for ma, ton in [("NK-01", 10), ("NK-02", 12)]:
        assert (
            client.post(
                "/api/products",
                headers=admin,
                json={
                    "ma_sp": ma,
                    "ten_sp": f"Hàng {ma}",
                    "ma_loai_sp": "REF21",
                    "ma_ncc": "REF21",
                    "don_gia": 100000,
                    "ton_kho": ton,
                },
            ).status_code
            == 201
        )

    file_loi = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [["NK-01", 20, "Hợp lệ"], ["NK-02", -5, "Âm"]],
    )
    r_err = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-NK-01"},
        files={"file": ("nk_loi.xlsx", file_loi, MIME_XLSX)},
    )
    assert r_err.status_code == 422
    assert r_err.json()["danh_sach_loi"][0]["dong"] == 3
    assert r_err.json()["danh_sach_loi"][0]["cot"] == "so_luong_nhap"
    assert client.get("/api/products/NK-01", headers=admin).json()["ton_kho"] == 10
    assert client.get("/api/products/NK-02", headers=admin).json()["ton_kho"] == 12

    file_ok = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [["NK-01", 20, "Nhập đợt 1"], ["NK-02", 5, "Nhập đợt 1"]],
    )
    p1 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-NK-01"},
        files={"file": ("nk_ok.xlsx", file_ok, MIME_XLSX)},
    ).json()

    assert client.post("/api/products/NK-01/restock", headers=admin, json={"so_luong": 1}).status_code == 200
    r_stale = client.post(
        "/api/imports/LO-NK-01/confirm",
        headers=admin,
        json={"ma_bam_file": p1["ma_bam_file"], "ma_phien_preview": p1["ma_phien_preview"]},
    )
    assert r_stale.status_code == 409 and r_stale.json()["yeu_cau_preview_lai"] is True
    assert r_stale.json()["san_pham_thay_doi"][0]["ma_sp"] == "NK-01"
    assert client.get("/api/products/NK-01", headers=admin).json()["ton_kho"] == 11
    assert client.get("/api/products/NK-02", headers=admin).json()["ton_kho"] == 12

    p2 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-NK-01"},
        files={"file": ("nk_ok.xlsx", file_ok, MIME_XLSX)},
    ).json()

    ban_goc = DichVuKho.thay_doi_ton_kho_trong_giao_dich
    dem = {"n": 0}

    def loi_o_dong_thu_hai(self, *args, **kwargs):
        dem["n"] += 1
        if dem["n"] == 2:
            raise OperationalError("INSERT", {}, Exception("Lỗi giả lập ở dòng 2"))
        return ban_goc(self, *args, **kwargs)

    with patch.object(DichVuKho, "thay_doi_ton_kho_trong_giao_dich", loi_o_dong_thu_hai):
        with pytest.raises(OperationalError):
            client.post(
                "/api/imports/LO-NK-01/confirm",
                headers=admin,
                json={"ma_bam_file": p2["ma_bam_file"], "ma_phien_preview": p2["ma_phien_preview"]},
            )

    assert client.get("/api/products/NK-01", headers=admin).json()["ton_kho"] == 11
    assert client.get("/api/products/NK-02", headers=admin).json()["ton_kho"] == 12
    assert client.get("/api/imports/LO-NK-01", headers=admin).json()["trang_thai"] == "PREVIEW"

    assert (
        client.post(
            "/api/imports/LO-NK-01/confirm",
            headers=admin,
            json={"ma_bam_file": p2["ma_bam_file"], "ma_phien_preview": p2["ma_phien_preview"]},
        ).status_code
        == 200
    )
    assert client.get("/api/products/NK-01", headers=admin).json()["ton_kho"] == 31
    assert client.get("/api/products/NK-02", headers=admin).json()["ton_kho"] == 17
    assert len(client.get("/api/imports", headers=admin).json()) == 1


def test_import_san_pham_moi_bi_chen_ngang_sau_preview(client):
    """Nếu 1 mã SP mới bị tạo chen ngang sau preview thì confirm phải từ chối 409 và không tạo lửng SP còn lại."""
    admin = dang_nhap(client, "admin")
    file_ok = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [
            ["SP-RACE-1", "Sản phẩm 1", "REF21", "REF21", 100000, 5],
            ["SP-RACE-2", "Sản phẩm 2", "REF21", "REF21", 200000, 3],
        ],
    )
    r_prev = client.post(
        "/api/imports/products/preview",
        headers=admin,
        data={"ma_lo": "LO-RACE"},
        files={"file": ("race.xlsx", file_ok, MIME_XLSX)},
    )
    assert r_prev.status_code == 200

    assert (
        client.post(
            "/api/products",
            headers=admin,
            json={
                "ma_sp": "SP-RACE-2",
                "ten_sp": "Đã tạo trước",
                "ma_loai_sp": "REF21",
                "ma_ncc": "REF21",
                "don_gia": 200000,
                "ton_kho": 1,
            },
        ).status_code
        == 201
    )

    r_conf = client.post(
        "/api/imports/LO-RACE/confirm",
        headers=admin,
        json={
            "ma_bam_file": r_prev.json()["ma_bam_file"],
            "ma_phien_preview": r_prev.json()["ma_phien_preview"],
        },
    )
    assert r_conf.status_code == 409 and r_conf.json()["yeu_cau_preview_lai"] is True
    assert client.get("/api/products/SP-RACE-1", headers=admin).status_code == 404


@pytest.mark.parametrize(
    "nhan,gia_tri_loi",
    [
        ("datetime", datetime(2026, 12, 26, 8, 30, 0)),
        ("date", date(2026, 12, 26)),
        ("time", time(9, 15, 0)),
        ("bool", True),
    ],
)
def test_nhap_kho_sai_kieu_du_lieu_tra_422(client, nhan, gia_tri_loi):
    """Cột so_luong_nhap chứa datetime/date/time/boolean thực sự của Excel phải trả 422, không gây 500."""
    admin = dang_nhap(client, "admin")
    file_bytes = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [["SP21", gia_tri_loi, f"Test {nhan}"]],
    )
    res = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": f"LO-ERR-{nhan}"},
        files={"file": (f"{nhan}.xlsx", file_bytes, MIME_XLSX)},
    )
    assert res.status_code == 422, res.text
    body = res.json()
    assert body["trang_thai"] == "INVALID"
    assert body["danh_sach_loi"][0]["dong"] == 2
    assert body["danh_sach_loi"][0]["cot"] == "so_luong_nhap"
    assert body["danh_sach_loi"][0]["nguyen_nhan"]
    with SessionLocal() as db:
        assert db.get(SanPham, "SP21").ton_kho == 0
        assert list(db.scalars(select(LichSuKho).where(LichSuKho.ma_sp == "SP21"))) == []


@pytest.mark.parametrize(
    "nhan,don_gia,ton_dau,cot_ky_vong",
    [
        ("don_gia_datetime", datetime(2026, 12, 26, 0, 0), 5, "don_gia"),
        ("don_gia_date", date(2026, 12, 26), 5, "don_gia"),
        ("ton_dau_datetime", 100000, datetime(2026, 12, 26, 10, 0), "ton_dau"),
        ("ton_dau_date", 100000, date(2026, 12, 26), "ton_dau"),
    ],
)
def test_tao_san_pham_sai_kieu_ngay_thang_tra_422(client, nhan, don_gia, ton_dau, cot_ky_vong):
    """Cột don_gia hoặc ton_dau chứa kiểu ngày tháng thực sự của Excel phải trả 422 và không tạo SP."""
    admin = dang_nhap(client, "admin")
    file_bytes = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [["SP-DATE-1", "Sản phẩm test", "REF21", "REF21", don_gia, ton_dau]],
    )
    res = client.post(
        "/api/imports/products/preview",
        headers=admin,
        data={"ma_lo": f"LO-{nhan}"},
        files={"file": (f"{nhan}.xlsx", file_bytes, MIME_XLSX)},
    )
    assert res.status_code == 422, res.text
    assert any(item["dong"] == 2 and item["cot"] == cot_ky_vong for item in res.json()["danh_sach_loi"])
    assert client.get("/api/products/SP-DATE-1", headers=admin).status_code == 404


def test_nhieu_dong_sai_kieu_va_truy_van_lai_lo_invalid(client):
    """File trộn dòng hợp lệ + nhiều dòng sai kiểu trả 422 và vẫn truy vấn lại được lô INVALID qua GET."""
    admin = dang_nhap(client, "admin")
    file_bytes = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap", "ghi_chu"],
        [
            ["SP21", 5, "Dòng hợp lệ"],
            ["SP21", datetime(2026, 12, 26, 8, 0), "Trùng mã và kiểu datetime"],
            ["SP_KHONG_CO", date(2026, 12, 26), "Mã không tồn tại và kiểu date"],
            ["SP21", time(14, 30), "Kiểu time"],
            ["SP21", False, "Kiểu boolean"],
        ],
    )
    r_prev = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-MIX-INVALID"},
        files={"file": ("mix_invalid.xlsx", file_bytes, MIME_XLSX)},
    )
    assert r_prev.status_code == 422, r_prev.text
    body = r_prev.json()
    assert body["so_dong_hop_le"] == 1 and body["so_dong_loi"] == 4
    assert {item["dong"] for item in body["danh_sach_loi"]} == {3, 4, 5, 6}

    r_get = client.get("/api/imports/LO-MIX-INVALID", headers=admin)
    assert r_get.status_code == 200, r_get.text
    chi_tiet = r_get.json()
    assert chi_tiet["trang_thai"] == "INVALID"
    assert len(chi_tiet["danh_sach_loi"]) == len(body["danh_sach_loi"])
    assert chi_tiet["giao_dich_kho"] == []
    with SessionLocal() as db:
        assert db.get(SanPham, "SP21").ton_kho == 0


def test_ma_phien_preview_va_chong_xac_nhan_nham(client):
    """Mỗi lần preview sinh ma_phien_preview mới; từ chối phiên cũ/sai/thiếu và khi tồn kho đổi sau preview."""
    admin = dang_nhap(client, "admin")
    assert (
        client.post(
            "/api/products",
            headers=admin,
            json={
                "ma_sp": "SP01",
                "ten_sp": "Sản phẩm SP01",
                "ma_loai_sp": "REF21",
                "ma_ncc": "REF21",
                "don_gia": 100000,
                "ton_kho": 25,
            },
        ).status_code
        == 201
    )

    file_lo1 = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP01", 3]])
    p1 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO1"},
        files={"file": ("lo1.xlsx", file_lo1, MIME_XLSX)},
    ).json()
    assert p1.get("ma_phien_preview")

    assert client.post("/api/products/SP01/restock", headers=admin, json={"so_luong": 1}).status_code == 200
    p2 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO1"},
        files={"file": ("lo1.xlsx", file_lo1, MIME_XLSX)},
    ).json()
    assert p2["ma_bam_file"] == p1["ma_bam_file"]
    assert p2["ma_phien_preview"] != p1["ma_phien_preview"]

    assert (
        client.post(
            "/api/imports/LO1/confirm",
            headers=admin,
            json={"ma_bam_file": p1["ma_bam_file"], "ma_phien_preview": p1["ma_phien_preview"]},
        ).status_code
        == 409
    )
    assert client.get("/api/products/SP01", headers=admin).json()["ton_kho"] == 26

    assert (
        client.post(
            "/api/imports/LO1/confirm",
            headers=admin,
            json={"ma_bam_file": "0" * 64, "ma_phien_preview": p2["ma_phien_preview"]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/imports/LO1/confirm",
            headers=admin,
            json={"ma_bam_file": p2["ma_bam_file"], "ma_phien_preview": "00000000-0000-0000-0000-000000000000"},
        ).status_code
        == 409
    )
    assert (
        client.post("/api/imports/LO1/confirm", headers=admin, json={"ma_bam_file": p2["ma_bam_file"]}).status_code
        == 422
    )

    assert client.post("/api/products/SP01/restock", headers=admin, json={"so_luong": 1}).status_code == 200
    r_stale = client.post(
        "/api/imports/LO1/confirm",
        headers=admin,
        json={"ma_bam_file": p2["ma_bam_file"], "ma_phien_preview": p2["ma_phien_preview"]},
    )
    assert r_stale.status_code == 409 and r_stale.json()["yeu_cau_preview_lai"] is True
    assert client.get("/api/products/SP01", headers=admin).json()["ton_kho"] == 27

    p3 = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO1"},
        files={"file": ("lo1.xlsx", file_lo1, MIME_XLSX)},
    ).json()
    assert (
        client.post(
            "/api/imports/LO1/confirm",
            headers=admin,
            json={"ma_bam_file": p3["ma_bam_file"], "ma_phien_preview": p3["ma_phien_preview"]},
        ).status_code
        == 200
    )
    assert client.get("/api/products/SP01", headers=admin).json()["ton_kho"] == 30

    assert (
        client.post(
            "/api/imports/LO1/confirm",
            headers=admin,
            json={"ma_bam_file": p3["ma_bam_file"], "ma_phien_preview": p3["ma_phien_preview"]},
        ).status_code
        == 409
    )
    assert client.get("/api/products/SP01", headers=admin).json()["ton_kho"] == 30


def test_lo_cu_khong_co_ma_phien_yeu_cau_preview_lai(client):
    """Lô PREVIEW cũ có ma_phien_preview = NULL phải trả 409 yêu cầu preview lại trước khi xác nhận."""
    admin = dang_nhap(client, "admin")
    file_lo = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP21", 2]])
    p = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-LEGACY"},
        files={"file": ("legacy.xlsx", file_lo, MIME_XLSX)},
    ).json()

    with SessionLocal() as db:
        lo = db.get(LoImport, "LO-LEGACY")
        lo.ma_phien_preview = None
        db.commit()

    r_conf = client.post(
        "/api/imports/LO-LEGACY/confirm",
        headers=admin,
        json={"ma_bam_file": p["ma_bam_file"], "ma_phien_preview": p["ma_phien_preview"]},
    )
    assert r_conf.status_code == 409 and r_conf.json().get("yeu_cau_preview_lai") is True


def test_tinh_bat_bien_hoan_toan_sau_confirm(client):
    """Sau khi xác nhận lô thành công, mọi yêu cầu preview/confirm lại cùng mã lô đều bị từ chối 409."""
    admin = dang_nhap(client, "admin")
    file_a = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 5, "File A"]])
    file_b = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", 9, "File B"]])
    file_c_loi = tao_bytes_xlsx(["ma_sp", "so_luong_nhap", "ghi_chu"], [["SP21", -9, "File lỗi"]])

    prev_a = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "L1_D"},
        files={"file": ("file_a.xlsx", file_a, MIME_XLSX)},
    ).json()
    assert (
        client.post(
            "/api/imports/L1_D/confirm",
            headers=admin,
            json={"ma_bam_file": prev_a["ma_bam_file"], "ma_phien_preview": prev_a["ma_phien_preview"]},
        ).status_code
        == 200
    )

    snapshot_truoc = client.get("/api/imports/L1_D", headers=admin).json()
    lich_su_truoc = client.get(
        "/api/inventory/history", headers=admin, params={"ma_sp": "SP21", "sap_xep": "asc"}
    ).json()
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 5

    for ten_f, nd_f in [("file_a.xlsx", file_a), ("file_b.xlsx", file_b), ("file_c_loi.xlsx", file_c_loi)]:
        assert (
            client.post(
                "/api/imports/restock/preview",
                headers=admin,
                data={"ma_lo": "L1_D"},
                files={"file": (ten_f, nd_f, MIME_XLSX)},
            ).status_code
            == 409
        )
    assert (
        client.post(
            "/api/imports/L1_D/confirm",
            headers=admin,
            json={"ma_bam_file": prev_a["ma_bam_file"], "ma_phien_preview": prev_a["ma_phien_preview"]},
        ).status_code
        == 409
    )

    assert client.get("/api/imports/L1_D", headers=admin).json() == snapshot_truoc
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 5
    assert (
        client.get(
            "/api/inventory/history", headers=admin, params={"ma_sp": "SP21", "sap_xep": "asc"}
        ).json()
        == lich_su_truoc
    )


@pytest.mark.parametrize(
    "nhan,gia_tri_thua",
    [
        ("so_18", 18),
        ("chuoi", "dữ liệu thừa"),
        ("so_0", 0),
        ("bool_false", False),
    ],
)
def test_cot_khong_tieu_de_chua_du_lieu_tra_422(client, nhan, gia_tri_thua):
    """Cột ngoài header chứa 18, chuỗi, 0 hoặc False phải trả 422 chỉ rõ C2 và không đổi DB."""
    admin = dang_nhap(client, "admin")
    file_bytes = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP21", 5, gia_tri_thua]])
    res = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": f"LO-THUA-{nhan}"},
        files={"file": (f"{nhan}.xlsx", file_bytes, MIME_XLSX)},
    )
    assert res.status_code == 422, res.text
    body = res.json()
    assert "C2" in body["detail"] or any(
        e.get("cot") == "C2" and e.get("dong") == 2 for e in body.get("danh_sach_loi", [])
    )
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 0


def test_cac_truong_hop_bien_cot_khong_tieu_de(client):
    """Cột trống chỉ có định dạng vẫn hợp lệ 200; header trống giữa, dữ liệu thừa dòng cuối và mẫu tạo SP trả 422."""
    admin = dang_nhap(client, "admin")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ma_sp", "so_luong_nhap"])
    ws.append(["SP21", 5])
    ws["C2"].value = None
    ws["C2"].fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
    ws["C2"].font = Font(bold=True)
    ws["D2"].value = "   "
    buf = io.BytesIO()
    wb.save(buf)
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            data={"ma_lo": "LO-FMT"},
            files={"file": ("fmt_only.xlsx", buf.getvalue(), MIME_XLSX)},
        ).status_code
        == 200
    )

    file_mid = tao_bytes_xlsx(["ma_sp", None, "so_luong_nhap"], [["SP21", "x", 5]])
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("mid_empty.xlsx", file_mid, MIME_XLSX)},
        ).status_code
        == 422
    )

    file_cuoi = tao_bytes_xlsx(
        ["ma_sp", "so_luong_nhap"],
        [["SP21", 5], [None, None], [None, None, 99]],
    )
    r_cuoi = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        files={"file": ("last_extra.xlsx", file_cuoi, MIME_XLSX)},
    )
    assert r_cuoi.status_code == 422
    assert any(e.get("cot") == "C4" for e in r_cuoi.json().get("danh_sach_loi", []))

    file_sp_thua = tao_bytes_xlsx(
        ["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"],
        [["SP-THUA-NEW", "Bàn mới", "REF21", "REF21", 100000, 5, "dư cột G"]],
    )
    r_sp = client.post(
        "/api/imports/products/preview",
        headers=admin,
        files={"file": ("sp_extra.xlsx", file_sp_thua, MIME_XLSX)},
    )
    assert r_sp.status_code == 422
    assert any(e.get("cot") == "G2" for e in r_sp.json().get("danh_sach_loi", []))
    assert client.get("/api/products/SP-THUA-NEW", headers=admin).status_code == 404


@pytest.mark.parametrize(
    "nhan,cong_thuc",
    [
        ("cong_9_9", "=9+9"),
        ("sum", "=SUM(1,2)"),
        ("chuoi_rong", '=""'),
        ("bang_0", "=0"),
        ("false", "=FALSE()"),
    ],
)
def test_cong_thuc_o_cot_khong_tieu_de_tra_422(client, nhan, cong_thuc):
    """Công thức Excel chưa có cached value ở ô C2 phải trả 422 và không thay đổi tồn kho."""
    admin = dang_nhap(client, "admin")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ma_sp", "so_luong_nhap"])
    ws.append(["SP21", 5])
    ws["C2"] = cong_thuc
    buf = io.BytesIO()
    wb.save(buf)

    res = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": f"LO-CT-{nhan}"},
        files={"file": (f"{nhan}.xlsx", buf.getvalue(), MIME_XLSX)},
    )
    assert res.status_code == 422, res.text
    body = res.json()
    assert "C2" in body["detail"]
    assert any(
        e["dong"] == 2 and e["cot"] == "C2" and "công thức" in e["nguyen_nhan"].lower()
        for e in body.get("danh_sach_loi", [])
    )
    with SessionLocal() as db:
        assert db.get(SanPham, "SP21").ton_kho == 0
        assert list(db.query(LichSuKho).filter(LichSuKho.ma_sp == "SP21")) == []


def test_cong_thuc_ngoai_header_nang_cao_va_file_mau(client):
    """Kiểm tra công thức ở cột xa F2/Z5, mẫu tạo SP (G2), ô format trống, bảo vệ lô CONFIRMED và file mẫu hợp lệ."""
    admin = dang_nhap(client, "admin")
    assert (
        client.post(
            "/api/products",
            headers=admin,
            json={
                "ma_sp": "SP22",
                "ten_sp": "SP thứ hai",
                "ma_loai_sp": "REF21",
                "ma_ncc": "REF21",
                "don_gia": 120000,
                "ton_kho": 0,
            },
        ).status_code
        == 201
    )

    wb_xa = openpyxl.Workbook()
    ws_xa = wb_xa.active
    ws_xa.append(["ma_sp", "so_luong_nhap"])
    ws_xa.append(["SP21", 5])
    ws_xa.append(["SP22", 3])
    ws_xa["F2"] = "=1+1"
    ws_xa["Z5"] = "=SUM(10,20)"
    buf_xa = io.BytesIO()
    wb_xa.save(buf_xa)
    r_xa = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-CT-XA"},
        files={"file": ("far_formula.xlsx", buf_xa.getvalue(), MIME_XLSX)},
    )
    assert r_xa.status_code == 422
    assert {"F2", "Z5"} <= {e["cot"] for e in r_xa.json().get("danh_sach_loi", [])}

    wb_sp = openpyxl.Workbook()
    ws_sp = wb_sp.active
    ws_sp.append(["ma_sp", "ten_sp", "ma_loai_sp", "ma_ncc", "don_gia", "ton_dau"])
    ws_sp.append(["SP-CT-NEW", "Sản phẩm công thức", "REF21", "REF21", 100000, 5])
    ws_sp["G2"] = "=5*2"
    buf_sp = io.BytesIO()
    wb_sp.save(buf_sp)
    r_sp = client.post(
        "/api/imports/products/preview",
        headers=admin,
        files={"file": ("sp_formula.xlsx", buf_sp.getvalue(), MIME_XLSX)},
    )
    assert r_sp.status_code == 422
    assert any(e["cot"] == "G2" for e in r_sp.json().get("danh_sach_loi", []))
    assert client.get("/api/products/SP-CT-NEW", headers=admin).status_code == 404

    wb_fmt = openpyxl.Workbook()
    ws_fmt = wb_fmt.active
    ws_fmt.append(["ma_sp", "so_luong_nhap"])
    ws_fmt.append(["SP21", 5])
    ws_fmt["C2"].value = None
    ws_fmt["C2"].fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    ws_fmt["C2"].font = Font(bold=True)
    ws_fmt["Z5"].value = "   "
    buf_fmt = io.BytesIO()
    wb_fmt.save(buf_fmt)
    r_fmt = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-CT-OK"},
        files={"file": ("fmt_only.xlsx", buf_fmt.getvalue(), MIME_XLSX)},
    )
    assert r_fmt.status_code == 200

    for gia_tri in (0, False, 18, "thừa", date(2026, 12, 26), datetime(2026, 12, 26, 9, 0)):
        wb_b = openpyxl.Workbook()
        ws_b = wb_b.active
        ws_b.append(["ma_sp", "so_luong_nhap"])
        ws_b.append(["SP21", 5])
        ws_b["C2"] = gia_tri
        buf_b = io.BytesIO()
        wb_b.save(buf_b)
        assert (
            client.post(
                "/api/imports/restock/preview",
                headers=admin,
                files={"file": ("extra.xlsx", buf_b.getvalue(), MIME_XLSX)},
            ).status_code
            == 422
        )

    p_ok = r_fmt.json()
    assert (
        client.post(
            "/api/imports/LO-CT-OK/confirm",
            headers=admin,
            json={"ma_bam_file": p_ok["ma_bam_file"], "ma_phien_preview": p_ok["ma_phien_preview"]},
        ).status_code
        == 200
    )
    snap_truoc = client.get("/api/imports/LO-CT-OK", headers=admin).json()
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            data={"ma_lo": "LO-CT-OK"},
            files={"file": ("far_formula.xlsx", buf_xa.getvalue(), MIME_XLSX)},
        ).status_code
        == 409
    )
    assert client.get("/api/imports/LO-CT-OK", headers=admin).json() == snap_truoc
    assert client.get("/api/products/SP21", headers=admin).json()["ton_kho"] == 5

    seed_demo.nap_du_lieu_demo_tren_engine(SessionLocal.kw["bind"])
    admin_demo = dang_nhap(client, "admin_01", "Admin@123")
    thu_muc_mau = THU_MUC_GOC / "data" / "samples" / "import"
    for endpoint, ten_file in [
        ("/api/imports/products/preview", "mau_tao_san_pham_hop_le.xlsx"),
        ("/api/imports/restock/preview", "mau_nhap_them_hang_hop_le.xlsx"),
    ]:
        r_sample = client.post(
            endpoint,
            headers=admin_demo,
            files={"file": (ten_file, (thu_muc_mau / ten_file).read_bytes(), MIME_XLSX)},
        )
        assert r_sample.status_code == 200, f"{ten_file}: {r_sample.text}"
