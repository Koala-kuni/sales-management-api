"""Kiểm thử Postman Collection tổng hợp: v2.1, bao phủ 55/55 (100%) API, không còn port 8001 và mô phỏng 2 kịch bản Superstore."""

from __future__ import annotations

import io
import json
import re
from uuid import uuid4

import openpyxl

from app.main import app as fastapi_app
from tests.helpers.database import THU_MUC_GOC
from tests.helpers.excel import MIME_XLSX
from tests.test_superstore_import import superstore_client  # noqa: F401

DUONG_DAN_COLLECTION = THU_MUC_GOC / "postman" / "Sales_Management_API.postman_collection.json"


def _duyet_requests(items: list[dict]) -> list[dict]:
    ds: list[dict] = []
    for item in items:
        if "item" in item:
            ds.extend(_duyet_requests(item["item"]))
        else:
            ds.append(item)
    return ds


def test_cau_truc_collection_va_bao_phu_100_phan_tram_55_api():
    """Xác minh Collection v2.1 hợp lệ, chỉ dùng port 8000, không còn 4 API đã xóa và phủ 55/55 endpoint."""
    noi_dung_tho = DUONG_DAN_COLLECTION.read_text(encoding="utf-8")
    assert "/Users/" not in noi_dung_tho and "neon.tech" not in noi_dung_tho
    assert "8001" not in noi_dung_tho and "superstoreBaseUrl" not in noi_dung_tho
    assert "/api/imports/templates/" not in noi_dung_tho
    assert "/api/imports/products/preview" not in noi_dung_tho
    assert "/api/imports/restock/preview" not in noi_dung_tho

    pm_data = json.loads(noi_dung_tho)
    assert "v2.1.0/collection.json" in pm_data["info"]["schema"]

    cac_bien = {v["key"]: v["value"] for v in pm_data["variable"]}
    assert cac_bien["baseUrl"] == "http://127.0.0.1:8000"
    assert cac_bien["adminToken"] == "" and cac_bien["staffToken"] == ""
    assert {
        "baseUrl",
        "adminToken",
        "staffToken",
        "adminUsername",
        "adminPassword",
        "staffUsername",
        "staffPassword",
        "superstoreMaLo",
        "superstoreMaBam",
        "superstoreMaPhien",
        "demoMaSanPham",
        "demoTonBanDau",
        "demoMaKhachHang",
        "demoMaDonHangMoi",
    } <= cac_bien.keys()

    schema = fastapi_app.openapi()
    api_eps = {
        (m.upper(), path)
        for path, methods in schema["paths"].items()
        for m in methods
        if m.lower() in ("get", "post", "put", "patch", "delete")
    }
    assert len(api_eps) == 55

    all_reqs = _duyet_requests(pm_data["item"])
    covered = set()
    for muc in all_reqs:
        req = muc["request"]
        url_raw = req["url"] if isinstance(req["url"], str) else req["url"]["raw"]
        assert url_raw.startswith("{{baseUrl}}/")
        path = url_raw.replace("{{baseUrl}}", "").split("?", 1)[0]
        method = req["method"].upper()
        for m, tmpl in api_eps:
            if m == method and re.match("^" + re.sub(r"\{[^}]+\}", "[^/]+", tmpl) + "$", path):
                covered.add((m, tmpl))
        for field in req.get("body", {}).get("formdata", []):
            if field.get("type") == "file":
                assert (THU_MUC_GOC / field["src"]).is_file(), f"Thiếu file {field['src']}"

    assert api_eps - covered == set(), f"Thiếu endpoint trong Postman: {sorted(api_eps - covered)}"


def test_mo_phong_chay_tuan_tu_hai_kich_ban_postman_superstore(superstore_client):  # noqa: F811
    """Mô phỏng chạy tuần tự Folder 15 (Import Superstore lần đầu) và Folder 16 (Demo nghiệp vụ Superstore)."""
    client, _ = superstore_client
    pm_data = json.loads(DUONG_DAN_COLLECTION.read_text(encoding="utf-8"))
    f15 = next(f for f in pm_data["item"] if f["name"].startswith("15. Kịch bản 1"))
    f16 = next(f for f in pm_data["item"] if f["name"].startswith("16. Kịch bản 2"))

    bien = {v["key"]: v["value"] for v in pm_data["variable"]}
    bien["baseUrl"] = ""

    def thay_bien(chuoi: str) -> str:
        kq = chuoi
        for k, v in bien.items():
            kq = kq.replace("{{" + k + "}}", str(v))
        return kq

    excel_kho_bytes: bytes | None = None
    excel_kd_bytes: bytes | None = None

    for muc in [*f15["item"], *f16["item"]]:
        req = muc["request"]
        # Mô phỏng Pre-request sinh mã đơn động
        for ev in muc.get("event", []):
            if ev.get("listen") == "prerequest":
                script_pre = "\n".join(ev["script"]["exec"])
                if "demoMaDonHangMoi" in script_pre:
                    bien["demoMaDonHangMoi"] = "DH-DEMO-" + uuid4().hex[:8].upper()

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
                    assert duong_dan_file.is_file(), f"Thiếu file: {item['src']}"
                    files_fields[item["key"]] = (duong_dan_file.name, duong_dan_file.read_bytes(), MIME_XLSX)
                else:
                    data_fields[item["key"]] = thay_bien(item.get("value", ""))
            res = client.request(req["method"], url, headers=headers, data=data_fields, files=files_fields)
        else:
            res = client.request(req["method"], url, headers=headers)

        test_ev = next(e for e in muc["event"] if e.get("listen") == "test")
        script_text = "\n".join(test_ev["script"]["exec"])
        ma_ky_vong = int(script_text.split("status(")[1].split(")")[0])
        assert res.status_code == ma_ky_vong, (
            f"Bước '{muc['name']}': mong đợi {ma_ky_vong}, nhận {res.status_code}: {res.text}"
        )

        # Cập nhật biến động theo response giống script Postman
        if url == "/api/auth/login" and res.status_code == 200:
            role = res.json()["tai_khoan"]["vai_tro"]
            bien["adminToken" if role == "ADMIN" else "staffToken"] = res.json()["access_token"]
        elif url == "/api/imports/superstore/preview" and res.status_code == 200:
            d = res.json()
            bien["superstoreMaLo"] = d["ma_lo"]
            bien["superstoreMaBam"] = d["ma_bam_file"]
            bien["superstoreMaPhien"] = d["ma_phien_preview"]
        elif url == "/api/products?gioi_han=1" and res.status_code == 200:
            sp = res.json()[0]
            bien["demoMaSanPham"] = sp["ma_sp"]
            bien["demoTonBanDau"] = str(sp["ton_kho"])
        elif url == "/api/customers?gioi_han=1" and res.status_code == 200:
            bien["demoMaKhachHang"] = res.json()[0]["ma_kh"]
        elif "/api/reports/export/inventory" in url:
            excel_kho_bytes = res.content
        elif "/api/reports/export/business" in url:
            excel_kd_bytes = res.content

    assert excel_kho_bytes is not None and excel_kd_bytes is not None
    wb_kd = openpyxl.load_workbook(io.BytesIO(excel_kd_bytes), data_only=True)
    assert wb_kd["Tổng quan"]["B6"].value == 59727222326
    wb_kho = openpyxl.load_workbook(io.BytesIO(excel_kho_bytes), data_only=True)
    assert wb_kho.sheetnames == ["Xuất nhập tồn", "Nhật ký kho chi tiết", "Hàng dưới ngưỡng tồn kho"]


def test_thu_tu_collection_va_bien_postman():
    """Chạy từ DB mới theo thứ tự nhập, demo nghiệp vụ, kiểm tra theo nhóm."""
    folders = json.loads(DUONG_DAN_COLLECTION.read_text(encoding="utf-8"))["item"]
    assert [int(f["name"].split(".")[0]) for f in folders] == [15, 16, *range(15)]
    for item in _duyet_requests(folders):
        for event in item.get("event", []):
            script = "\n".join(event["script"]["exec"])
            assert not re.search(r"\b(?:const|let)\s+data\b", script), item["name"]
        assert "KH001" not in item["request"].get("body", {}).get("raw", "")
