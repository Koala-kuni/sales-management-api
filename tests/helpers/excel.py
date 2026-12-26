"""Tiện ích sinh file Excel (.xlsx) trong RAM phục vụ kiểm thử import/export."""

from __future__ import annotations

import io

import openpyxl

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def tao_bytes_xlsx(tieu_de: list[object], cac_dong: list[list[object]]) -> bytes:
    """Tạo workbook .xlsx đơn giản trong bộ nhớ RAM và trả về bytes."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(tieu_de)
    for dong in cac_dong:
        ws.append(dong)
    bo_dem = io.BytesIO()
    wb.save(bo_dem)
    return bo_dem.getvalue()
