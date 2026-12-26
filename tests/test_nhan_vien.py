"""Kiểm thử nghiệp vụ quản lý nhân viên và tài khoản (CRUD, phân quyền, khóa/mở, đặt lại mật khẩu)."""

from __future__ import annotations

from tests.helpers.auth import dang_nhap


def test_quan_ly_nhan_vien_va_tai_khoan_day_du(client):
    """Kiểm thử trọn vòng đời nhân viên, đăng ký tài khoản, đổi vai trò, khóa/mở, đặt lại mật khẩu và xóa mềm."""
    assert client.get("/api/health").json()["status"] == "ok"
    admin = dang_nhap(client, "admin_demo")
    nhan_vien = {"ma_nv": "NV04", "ho_ten": "Nguyễn An"}
    assert client.post("/api/employees", headers=admin, json=nhan_vien).status_code == 201
    assert client.get("/api/employees", headers=admin).is_success

    url = "/api/employees/NV04"
    assert client.put(url, headers=admin, json={"ho_ten": "An Nguyễn"}).is_success
    assert client.get(url, headers=admin).json()["ho_ten"] == "An Nguyễn"

    tk = {
        "ma_tk": "TK04",
        "ma_nv": "NV04",
        "ten_dang_nhap": "staff_04",
        "mat_khau": "Demo21@local",
        "vai_tro": "STAFF",
    }
    assert client.post("/api/auth/register", headers=admin, json=tk).status_code == 201
    staff = dang_nhap(client, "staff_04")
    assert client.get("/api/auth/me", headers=staff).json()["ma_nv"] == "NV04"
    assert client.get("/api/accounts", headers=staff).status_code == 403
    assert client.get("/api/accounts", headers=admin).is_success

    tk_url = "/api/accounts/TK04"
    assert client.get(tk_url, headers=admin).json()["vai_tro"] == "STAFF"
    assert client.patch(tk_url + "/role", headers=admin, json={"vai_tro": "ADMIN"}).is_success
    assert client.get("/api/accounts", headers=staff).is_success
    assert client.patch(tk_url + "/status", headers=admin, json={"dang_hoat_dong": False}).is_success
    assert client.get("/api/orders", headers=staff).status_code == 401
    assert client.patch(tk_url + "/status", headers=admin, json={"dang_hoat_dong": True}).is_success
    assert (
        client.patch(
            tk_url + "/reset-password",
            headers=admin,
            json={"mat_khau_moi": "NewPass@123"},
        ).is_success
    )
    moi = dang_nhap(client, "staff_04", "NewPass@123")
    assert client.delete(url, headers=admin).is_success
    assert client.get("/api/products", headers=moi).status_code == 401
