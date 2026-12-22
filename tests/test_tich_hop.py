"""Kiểm thử chức năng TV1 và liên kết giữa khách hàng, tài khoản với đơn hàng."""


def dang_nhap(client, ten, mat_khau="Demo21@local"):
    """Đăng nhập qua API của TV1 để lấy token dùng cho cả hai nhóm chức năng."""
    res = client.post("/api/auth/login", json={"ten_dang_nhap": ten, "mat_khau": mat_khau})
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


def test_nhan_vien_va_tai_khoan(client):
    assert client.get("/api/health").json()["status"] == "ok"
    admin = dang_nhap(client, "admin_demo")
    nhan_vien = {"ma_nv": "NV04", "ho_ten": "Nguyễn An"}
    assert client.post("/api/employees", headers=admin, json=nhan_vien).status_code == 201
    assert client.get("/api/employees", headers=admin).is_success
    url = "/api/employees/NV04"
    assert client.put(url, headers=admin, json={"ho_ten": "An Nguyễn"}).is_success
    assert client.get(url, headers=admin).json()["ho_ten"] == "An Nguyễn"
    tk = {"ma_tk": "TK04", "ma_nv": "NV04", "ten_dang_nhap": "staff_04",
          "mat_khau": "Demo21@local", "vai_tro": "STAFF"}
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
    assert client.patch(tk_url + "/reset-password", headers=admin,
                        json={"mat_khau_moi": "NewPass@123"}).is_success
    moi = dang_nhap(client, "staff_04", "NewPass@123")
    assert client.delete(url, headers=admin).is_success
    assert client.get("/api/products", headers=moi).status_code == 401


def test_khach_hang_va_don_hang(client):
    admin = dang_nhap(client, "admin_demo")
    staff = dang_nhap(client, "staff_demo")
    kh = {"ma_kh": "KH03", "ho_ten": "Trần An", "sdt": "0901234567"}
    assert client.post("/api/customers", headers=staff, json=kh).status_code == 201
    assert client.get("/api/customers?tu_khoa=0901234567", headers=staff).json()[0]["ma_kh"] == "KH03"
    url = "/api/customers/KH03"
    assert client.put(url, headers=staff, json={"dia_chi": "Hà Nội"}).is_success
    assert client.get(url, headers=admin).json()["dia_chi"] == "Hà Nội"
    assert client.post("/api/products/SP21/restock", headers=admin, json={"so_luong": 2}).is_success
    don = {"ma_kh": "KH03", "chi_tiet": [{"ma_sp": "SP21", "so_luong": 1}]}
    res = client.post("/api/orders", headers=staff, json=don)
    assert res.status_code == 201
    assert res.json()["ma_nv"] == "NVSTAFF" and res.json()["ma_kh"] == "KH03"
    assert client.delete(url, headers=admin).status_code == 409
    assert client.get(url, headers=staff).is_success
