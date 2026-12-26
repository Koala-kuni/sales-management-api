"""Kiểm thử xác nhận đã loại bỏ 4 endpoint import Excel cũ, OpenAPI 55 API và tiện ích chuẩn hóa JSON."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timezone
from decimal import Decimal
import math

from app.main import app as fastapi_app
from app.schemas.import_excel import LoiSuperstore, chuan_hoa_gia_tri_loi_json
from tests.helpers.auth import dang_nhap
from tests.helpers.excel import MIME_XLSX, tao_bytes_xlsx


def test_da_loai_bo_4_endpoint_import_excel_thong_thuong(client):
    """4 endpoint import sản phẩm mới và nhập thêm hàng phải bị loại bỏ hoàn toàn khỏi OpenAPI và runtime."""
    admin = dang_nhap(client, "admin")
    file_mau = tao_bytes_xlsx(["ma_sp", "so_luong_nhap"], [["SP21", 5]])

    spec = fastapi_app.openapi()
    paths = spec["paths"]
    assert "/api/imports/templates/{loai_mau}" not in paths
    assert "/api/imports/products/preview" not in paths
    assert "/api/imports/restock/preview" not in paths
    assert "/api/imports/{ma_lo}/confirm" not in paths

    assert client.get("/api/imports/templates/products", headers=admin).status_code == 404
    assert client.get("/api/imports/templates/restock", headers=admin).status_code == 404
    assert (
        client.post(
            "/api/imports/products/preview",
            headers=admin,
            files={"file": ("sp.xlsx", file_mau, MIME_XLSX)},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/imports/restock/preview",
            headers=admin,
            files={"file": ("nk.xlsx", file_mau, MIME_XLSX)},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/imports/LO-OLD/confirm",
            headers=admin,
            json={"ma_bam_file": "a" * 64, "ma_phien_preview": "phien-1"},
        ).status_code
        == 404
    )


def test_thong_ke_openapi_chinh_xac_55_api_12_nhom():
    """Đối chiếu OpenAPI Schema thực tế: đúng 55 API, 12 nhóm, 29 GET, 13 POST, 6 PUT, 3 PATCH, 4 DELETE."""
    spec = fastapi_app.openapi()
    methods = Counter()
    tags = set()
    total = 0

    for path, ops in spec["paths"].items():
        for m, op in ops.items():
            if m.lower() in {"get", "post", "put", "patch", "delete"}:
                total += 1
                methods[m.upper()] += 1
                for t in op.get("tags", []):
                    tags.add(t)

    assert total == 55
    assert len(tags) == 12
    assert dict(methods) == {
        "GET": 29,
        "POST": 13,
        "PUT": 6,
        "PATCH": 3,
        "DELETE": 4,
    }


def test_chuan_hoa_gia_tri_loi_json_an_toan_cho_kieu_excel():
    """Các kiểu đặc thù của openpyxl (datetime, date, time, Decimal, NaN/Inf) không được gây lỗi JSON 500."""
    assert chuan_hoa_gia_tri_loi_json(datetime(2026, 12, 26, 10, 30, tzinfo=timezone.utc)) == "2026-12-26T10:30:00+00:00"
    assert chuan_hoa_gia_tri_loi_json(date(2026, 12, 26)) == "2026-12-26"
    assert chuan_hoa_gia_tri_loi_json(time(9, 15, 0)) == "09:15:00"
    assert chuan_hoa_gia_tri_loi_json(Decimal("125000.50")) == "125000.50"
    assert chuan_hoa_gia_tri_loi_json(float("nan")) == "nan"
    assert chuan_hoa_gia_tri_loi_json(math.inf) == "inf"
    assert chuan_hoa_gia_tri_loi_json(True) is True

    loi = LoiSuperstore(
        sheet="Orders",
        dong=5,
        cot="Quantity",
        gia_tri=datetime(2026, 12, 26, 0, 0),
        nguyen_nhan="Sai kiểu dữ liệu ngày tháng",
    )
    assert loi.model_dump(mode="json")["gia_tri"] == "2026-12-26T00:00:00"
