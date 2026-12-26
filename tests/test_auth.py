"""Kiểm thử xác thực JWT, kiểm tra sức khỏe hệ thống và phân quyền cơ bản."""

from __future__ import annotations

from tests.helpers.auth import dang_nhap


def test_xac_thuc_health_va_phan_quyen_co_ban(client):
    """Kiểm tra Health Check, Swagger/OpenAPI, đăng nhập sai mật khẩu, /auth/me và 401/403."""
    assert client.get("/api/health").json()["status"] == "ok"
    assert "SwaggerUIBundle" in client.get("/docs").text
    paths = client.get("/openapi.json").json()["paths"]
    for prefix, key in [("/api/categories", "ma_loai_sp"), ("/api/suppliers", "ma_ncc")]:
        assert {"get", "post"} <= paths[prefix].keys()
        assert {"get", "put", "delete"} <= paths[f"{prefix}/{{{key}}}"].keys()

    # Sai mật khẩu hoặc chưa đăng nhập phải trả 401
    assert (
        client.post(
            "/api/auth/login",
            json={"ten_dang_nhap": "admin_demo", "mat_khau": "SaiMatKhau@123"},
        ).status_code
        == 401
    )
    assert client.get("/api/auth/me").status_code == 401

    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    assert client.get("/api/auth/me", headers=admin).json()["vai_tro"] == "ADMIN"
    assert client.get("/api/auth/me", headers=staff).json()["vai_tro"] == "STAFF"
    assert client.get("/api/accounts", headers=staff).status_code == 403
