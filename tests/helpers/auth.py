"""Tiện ích đăng nhập và tạo header Bearer Token cho kiểm thử API."""

from __future__ import annotations


def dang_nhap(client, ten: str = "admin", mat_khau: str = "Demo21@local") -> dict[str, str]:
    """Đăng nhập và trả về header Authorization dạng Bearer Token."""
    ten_dn = ten if "_" in ten else f"{ten}_demo"
    res = client.post(
        "/api/auth/login",
        json={"ten_dang_nhap": ten_dn, "mat_khau": mat_khau},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}
