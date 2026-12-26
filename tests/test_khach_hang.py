"""Kiểm thử nghiệp vụ quản lý khách hàng và ràng buộc liên kết đơn hàng."""

from __future__ import annotations

from tests.helpers.auth import dang_nhap


def test_quan_ly_khach_hang_va_lien_ket_don_hang(client):
    """Kiểm thử thêm, tìm kiếm, cập nhật khách hàng, lập đơn hàng và chặn xóa khi đã có đơn."""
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
