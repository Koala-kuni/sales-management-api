"""Chạy toàn bộ bộ Postman tổng hợp duy nhất (Sales_Management_API.postman_collection.json).

Hỗ trợ 2 chế độ:
1. Mặc định (chạy `pytest`): chạy qua FastAPI TestClient trên SQLite RAM (không cần bật server,
   không làm thay đổi dữ liệu thật trên Neon).
2. Kiểm thử trực tiếp trên server thật cổng 8000:
   PowerShell: $env:LIVE_BASE_URL="http://127.0.0.1:8000"; python -B -m pytest -p no:cacheprovider -v tests/test_postman_full.py
   macOS/Linux: LIVE_BASE_URL=http://127.0.0.1:8000 python -B -m pytest -p no:cacheprovider -v tests/test_postman_full.py
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import httpx

from app.core.security import bam_mat_khau
from app.database import SessionLocal
from app.models import (
    ChiTietDonHang,
    DonHang,
    KhachHang,
    LoaiSP,
    NhaCungCap,
    NhanVien,
    SanPham,
    TaiKhoan,
)

THU_MUC_GOC = Path(__file__).resolve().parents[1]
FILE_POSTMAN = THU_MUC_GOC / "postman" / "Sales_Management_API.postman_collection.json"
LIVE_BASE_URL = os.getenv("LIVE_BASE_URL", "").rstrip("/")


def _chuan_bi_du_lieu_sqlite() -> None:
    """Tạo bộ dữ liệu nền khớp với tài khoản/dữ liệu seed_superstore.py trong SQLite RAM."""
    with SessionLocal() as db:
        ds_nv = [
            NhanVien(ma_nv="NV001", ho_ten="Nguyễn Văn An", chuc_vu="Quản trị hệ thống"),
            NhanVien(ma_nv="NV002", ho_ten="Trần Thị Bình", chuc_vu="Nhân viên bán hàng"),
            NhanVien(ma_nv="NV003", ho_ten="Lê Văn Cường", chuc_vu="Trưởng nhóm bán hàng"),
        ]
        ds_tk = [
            TaiKhoan(
                ma_tk="TK001",
                ten_dang_nhap="admin_01",
                mat_khau_bam=bam_mat_khau("Admin@123"),
                vai_tro="ADMIN",
                ma_nv="NV001",
            ),
            TaiKhoan(
                ma_tk="TK002",
                ten_dang_nhap="staff_01",
                mat_khau_bam=bam_mat_khau("Staff@123"),
                vai_tro="STAFF",
                ma_nv="NV002",
            ),
            TaiKhoan(
                ma_tk="TK003",
                ten_dang_nhap="staff_02",
                mat_khau_bam=bam_mat_khau("Staff@123"),
                vai_tro="STAFF",
                ma_nv="NV003",
            ),
        ]
        kh = KhachHang(ma_kh="AA-10315", ho_ten="Alex Avila", dia_chi="Minneapolis, USA")
        loai = LoaiSP(ma_loai_sp="LSP01", ten_loai_sp="Bookcases", mo_ta="Tủ sách")
        ncc = NhaCungCap(ma_ncc="NCC001", ten_ncc="Nội thất SuperStore")
        sp = SanPham(
            ma_sp="FUR-BO-10001798",
            ten_sp="Bush Somerset Collection Bookcase",
            ma_loai_sp="LSP01",
            ma_ncc="NCC001",
            don_gia=Decimal("200000"),
            ton_kho=10,
        )
        dh = DonHang(
            ma_dh="CA-2014-SEED01",
            ngay_dh=datetime(2014, 6, 15, tzinfo=timezone.utc),
            thanh_tien=Decimal("400000"),
            ma_kh="AA-10315",
            ma_nv="NV002",
            trang_thai="COMPLETED",
        )
        dh.chi_tiet = [
            ChiTietDonHang(ma_sp="FUR-BO-10001798", so_luong=2, don_gia=Decimal("200000"))
        ]
        db.add_all([*ds_nv, *ds_tk, kh, loai, ncc, sp, dh])
        db.commit()


def _thay_bien(chuoi: str, bien: dict[str, str]) -> str:
    for khoa, gia_tri in bien.items():
        chuoi = chuoi.replace("{{" + khoa + "}}", gia_tri)
    return chuoi


def _trich_ma_http_ky_vong(muc: dict) -> int:
    for su_kien in muc.get("event", []):
        if su_kien.get("listen") == "test":
            toan_bo = "\n".join(su_kien.get("script", {}).get("exec", []))
            khop = re.search(r"status\((\d+)\)", toan_bo)
            if khop:
                return int(khop.group(1))
    raise AssertionError(f"Không tìm thấy mã HTTP kỳ vọng trong request: {muc['name']}")


def _duyet_tat_ca_request(danh_sach_muc: list[dict]) -> list[dict]:
    ket_qua: list[dict] = []
    for muc in danh_sach_muc:
        if "item" in muc:
            ket_qua.extend(_duyet_tat_ca_request(muc["item"]))
        else:
            ket_qua.append(muc)
    return ket_qua


def test_bo_postman_tong_hop(client) -> None:
    """Thực thi tuần tự toàn bộ 8 phân hệ trong Sales_Management_API.postman_collection.json."""
    bo_thu = json.loads(FILE_POSTMAN.read_text(encoding="utf-8"))
    bien: dict[str, str] = {
        "baseUrl": LIVE_BASE_URL,
        "runId": str(int(time.time() * 1000))[-4:],
        "adminToken": "",
        "staffToken": "",
        "staff2Token": "",
    }

    if LIVE_BASE_URL:
        bo_gui = httpx.Client(timeout=30.0)
    else:
        _chuan_bi_du_lieu_sqlite()
        bo_gui = client

    try:
        for muc in _duyet_tat_ca_request(bo_thu["item"]):
            req = muc["request"]
            url = _thay_bien(req["url"], bien)
            headers = {
                h["key"]: _thay_bien(h["value"], bien)
                for h in req.get("header", [])
            }
            raw_body = req.get("body", {}).get("raw")
            noi_dung = _thay_bien(raw_body, bien).encode("utf-8") if raw_body else None

            res = bo_gui.request(req["method"], url, headers=headers, content=noi_dung)
            ky_vong = _trich_ma_http_ky_vong(muc)
            assert res.status_code == ky_vong, (
                f"[{muc['name']}] Kỳ vọng {ky_vong}, nhận {res.status_code}: {res.text}"
            )

            # Tự động lưu JWT token đúng như script test trong Postman
            if url.endswith("/api/auth/login") and res.status_code == 200 and raw_body:
                tai_khoan = json.loads(_thay_bien(raw_body, bien))["ten_dang_nhap"]
                if tai_khoan == "admin_01":
                    bien["adminToken"] = res.json()["access_token"]
                elif tai_khoan == "staff_01":
                    bien["staffToken"] = res.json()["access_token"]
                elif tai_khoan == "staff_02":
                    bien["staff2Token"] = res.json()["access_token"]
    finally:
        if LIVE_BASE_URL:
            bo_gui.close()