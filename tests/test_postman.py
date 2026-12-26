"""Kiểm thử Postman Collection tổng hợp: cấu trúc v2.1, bao phủ 100% API, file Excel mẫu và mô phỏng demo 21 bước."""

from __future__ import annotations

import io
import json
import re

import openpyxl

from app.database import SessionLocal
from app.main import app as fastapi_app
from scripts import seed_demo
from tests.helpers.auth import dang_nhap
from tests.helpers.database import THU_MUC_GOC
from tests.helpers.excel import MIME_XLSX

DUONG_DAN_COLLECTION = THU_MUC_GOC / "postman" / "Sales_Management_API.postman_collection.json"


def _duyet_requests(items: list[dict]) -> list[dict]:
    ds: list[dict] = []
    for item in items:
        if "item" in item:
            ds.extend(_duyet_requests(item["item"]))
        else:
            ds.append(item)
    return ds


def test_cau_truc_collection_va_bao_phu_100_phan_tram_api():
    """Xác minh Collection v2.1 hợp lệ, đủ biến, không lộ secret/đường dẫn tuyệt đối và bao phủ 100% 57 endpoint."""
    noi_dung_tho = DUONG_DAN_COLLECTION.read_text(encoding="utf-8")
    assert "/Users/" not in noi_dung_tho and "neon.tech" not in noi_dung_tho
    pm_data = json.loads(noi_dung_tho)

    assert "v2.1.0/collection.json" in pm_data["info"]["schema"]

    cac_bien = {v["key"]: v["value"] for v in pm_data["variable"]}
    assert {
        "baseUrl",
        "superstoreBaseUrl",
        "adminToken",
        "staffToken",
        "superstoreAdminToken",
        "superstoreStaffToken",
        "adminUsername",
        "adminPassword",
        "staffUsername",
        "staffPassword",
        "maLoSanPham",
        "maBamSanPham",
        "maPhienSanPham",
        "maLoNhapKho",
        "maBamNhapKho",
        "maPhienNhapKho",
        "demoMaLoNhapKho",
        "demoMaBamNhapKho",
        "demoMaPhienNhapKho",
        "demoMaDonHang01",
        "demoMaDonHang02",
        "superstoreMaLo",
        "superstoreMaBam",
        "superstoreMaPhien",
    } <= cac_bien.keys()
    # Token mặc định phải để trống
    assert (
        cac_bien["adminToken"] == ""
        and cac_bien["staffToken"] == ""
        and cac_bien["superstoreAdminToken"] == ""
        and cac_bien["superstoreStaffToken"] == ""
    )

    # Thu thập toàn bộ 59 endpoint nghiệp vụ từ OpenAPI thực tế
    schema = fastapi_app.openapi()
    api_eps = {
        (m.upper(), path)
        for path, methods in schema["paths"].items()
        for m in methods
        if m.lower() in ("get", "post", "put", "patch", "delete")
    }
    assert len(api_eps) == 59

    all_reqs = _duyet_requests(pm_data["item"])
    covered = set()
    for muc in all_reqs:
        req = muc["request"]
        url_raw = req["url"] if isinstance(req["url"], str) else req["url"]["raw"]
        path = (
            url_raw.replace("{{superstoreBaseUrl}}", "")
            .replace("{{baseUrl}}", "")
            .split("?", 1)[0]
        )
        method = req["method"].upper()
        for m, tmpl in api_eps:
            if m == method and re.match("^" + re.sub(r"\{[^}]+\}", "[^/]+", tmpl) + "$", path):
                covered.add((m, tmpl))
        # Mọi file Excel tham chiếu trong formdata phải tồn tại thực tế dưới data/
        for field in req.get("body", {}).get("formdata", []):
            if field.get("type") == "file":
                assert field["src"].startswith("data/samples/import/") or field["src"] == "data/Dataset_Superstore.xlsx"
                assert (THU_MUC_GOC / field["src"]).is_file(), f"Thiếu file {field['src']}"

    assert api_eps - covered == set(), f"Thiếu endpoint trong Postman: {sorted(api_eps - covered)}"


def test_demo_khoi_tao_va_import_hai_lo_doc_lap(client):
    """Khởi tạo demo idempotent và preview/confirm độc lập 2 loại file Excel mẫu trong data/samples/import/."""
    engine = SessionLocal.kw["bind"]
    seed_demo.nap_du_lieu_demo_tren_engine(engine)
    kq2 = seed_demo.nap_du_lieu_demo_tren_engine(engine)
    assert kq2["so_san_pham_moi"] == 0 and kq2["so_ton_dau_moi"] == 0

    admin = dang_nhap(client, "admin_01", "Admin@123")
    thu_muc_import = THU_MUC_GOC / "data" / "samples" / "import"

    r_prev_sp = client.post(
        "/api/imports/products/preview",
        headers=admin,
        data={"ma_lo": "LO-SP-DEMO"},
        files={
            "file": (
                "mau_tao_san_pham_hop_le.xlsx",
                (thu_muc_import / "mau_tao_san_pham_hop_le.xlsx").read_bytes(),
                MIME_XLSX,
            )
        },
    )
    assert r_prev_sp.status_code == 200, r_prev_sp.text
    p_sp = r_prev_sp.json()

    r_prev_err = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-01"},
        files={
            "file": (
                "mau_nhap_them_hang_loi.xlsx",
                (thu_muc_import / "mau_nhap_them_hang_loi.xlsx").read_bytes(),
                MIME_XLSX,
            )
        },
    )
    assert r_prev_err.status_code == 422
    assert r_prev_err.json()["danh_sach_loi"][0]["dong"] == 3
    assert r_prev_err.json()["danh_sach_loi"][0]["cot"] == "so_luong_nhap"

    r_prev_nk = client.post(
        "/api/imports/restock/preview",
        headers=admin,
        data={"ma_lo": "LO-01"},
        files={
            "file": (
                "mau_nhap_them_hang_hop_le.xlsx",
                (thu_muc_import / "mau_nhap_them_hang_hop_le.xlsx").read_bytes(),
                MIME_XLSX,
            )
        },
    )
    assert r_prev_nk.status_code == 200, r_prev_nk.text
    p_nk = r_prev_nk.json()

    assert (
        client.post(
            "/api/imports/LO-01/confirm",
            headers=admin,
            json={"ma_bam_file": p_nk["ma_bam_file"], "ma_phien_preview": p_nk["ma_phien_preview"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/imports/LO-SP-DEMO/confirm",
            headers=admin,
            json={"ma_bam_file": p_sp["ma_bam_file"], "ma_phien_preview": p_sp["ma_phien_preview"]},
        ).status_code
        == 200
    )


def test_mo_phong_chay_tuan_tu_folder_demo_21_buoc(client):
    """Mô phỏng chạy tuần tự 21 bước trong folder '15. DEMO – Tổng tồn 41' qua FastAPI TestClient."""
    seed_demo.nap_du_lieu_demo_tren_engine(SessionLocal.kw["bind"])

    pm_data = json.loads(DUONG_DAN_COLLECTION.read_text(encoding="utf-8"))
    folder_demo = next(f for f in pm_data["item"] if f["name"] == "15. DEMO – Tổng tồn 41")
    assert len(folder_demo["item"]) == 21

    bien = {v["key"]: v["value"] for v in pm_data["variable"]}
    bien["baseUrl"] = ""

    def thay_bien(chuoi: str) -> str:
        kq = chuoi
        for k, v in bien.items():
            kq = kq.replace("{{" + k + "}}", str(v))
        return kq

    excel_kho_bytes: bytes | None = None
    excel_kd_bytes: bytes | None = None

    for muc in folder_demo["item"]:
        req = muc["request"]
        url_raw = req["url"] if isinstance(req["url"], str) else req["url"]["raw"]
        url = thay_bien(url_raw)
        headers = {h["key"]: thay_bien(h["value"]) for h in req.get("header", [])}
        body = req.get("body", {})
        mode = body.get("mode")

        if mode == "raw":
            res = client.request(req["method"], url, headers=headers, content=thay_bien(body.get("raw", "")))
        elif mode == "formdata":
            data_fields = {}
            files_fields = {}
            for item in body.get("formdata", []):
                if item.get("type") == "file":
                    duong_dan_file = THU_MUC_GOC / item["src"]
                    assert duong_dan_file.is_file(), f"Thiếu file mẫu: {item['src']}"
                    files_fields[item["key"]] = (duong_dan_file.name, duong_dan_file.read_bytes(), MIME_XLSX)
                else:
                    data_fields[item["key"]] = thay_bien(item.get("value", ""))
            res = client.request(req["method"], url, headers=headers, data=data_fields, files=files_fields)
        else:
            res = client.request(req["method"], url, headers=headers)

        script_text = "\n".join(muc["event"][0]["script"]["exec"])
        ma_ky_vong = int(script_text.split("status(")[1].split(")")[0])
        assert res.status_code == ma_ky_vong, f"Bước '{muc['name']}': mong đợi {ma_ky_vong}, nhận {res.status_code}: {res.text}"

        if url == "/api/auth/login":
            role = res.json()["tai_khoan"]["vai_tro"]
            bien["adminToken" if role == "ADMIN" else "staffToken"] = res.json()["access_token"]
        elif url == "/api/imports/restock/preview" and res.status_code == 200:
            bien["demoMaLoNhapKho"] = res.json()["ma_lo"]
            bien["demoMaBamNhapKho"] = res.json()["ma_bam_file"]
            bien["demoMaPhienNhapKho"] = res.json()["ma_phien_preview"]
        elif "/api/reports/export/inventory" in url:
            excel_kho_bytes = res.content
        elif "/api/reports/export/business" in url:
            excel_kd_bytes = res.content

    assert excel_kho_bytes is not None and excel_kd_bytes is not None
    wb_kho = openpyxl.load_workbook(io.BytesIO(excel_kho_bytes), data_only=True)
    ws_xnt = wb_kho["Xuất nhập tồn"]
    assert [ws_xnt.cell(6, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == ["OFF-BI-10003350", 10, 20, 8, 2, 0, 24]
    assert [ws_xnt.cell(7, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == ["TEC-AC-10003063", 12, 5, 0, 0, 0, 17]
    assert [ws_xnt.cell(8, c).value for c in (2, 5, 6, 7, 8, 9, 10)] == ["TỔNG CỘNG", 22, 25, 8, 2, 0, 41]

    wb_kd = openpyxl.load_workbook(io.BytesIO(excel_kd_bytes), data_only=True)
    ws_tq = wb_kd["Tổng quan"]
    assert ws_tq["B6"].value == 900000 and ws_tq["B7"].value == 1 and ws_tq["B8"].value == 1
