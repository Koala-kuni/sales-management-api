"""Kiểm thử quản lý sản phẩm, nhập kho thủ công, cảnh báo tồn thấp và giữ giá lịch sử đơn hàng."""

from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.dialects.postgresql import dialect

from app.database import SessionLocal
from app.models import ChiTietDonHang, DonHang
from app.schemas.san_pham import NhapKhoYeuCau
from app.services.san_pham import DichVuSanPham
from tests.helpers.auth import dang_nhap


def test_crud_tim_kiem_va_cap_nhat_san_pham(client):
    """Kiểm thử tạo, lọc/tìm kiếm, cập nhật giá/trạng thái kinh doanh và chặn sửa tồn trực tiếp."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    url = "/api/products"
    sp = {
        "ma_sp": "A",
        "ten_sp": "  Bàn gỗ  ",
        "ma_loai_sp": "REF21",
        "ma_ncc": "REF21",
        "don_gia": 50000,
        "ton_kho": 5,
    }
    assert client.get(url).status_code == 401
    assert client.post(url, headers=staff, json=sp).status_code == 403
    for gia in [-1, 0, 1.5, True, 10**16]:
        assert client.post(url, headers=admin, json=sp | {"don_gia": gia}).status_code == 422
    for cot in ["ma_loai_sp", "ma_ncc"]:
        assert client.post(url, headers=admin, json=sp | {cot: "SAI"}).status_code == 404

    tao = client.post(url, headers=admin, json=sp)
    assert tao.status_code == 201
    assert tao.json() == sp | {"ten_sp": "Bàn gỗ", "dang_kinh_doanh": True}
    assert client.post(url, headers=admin, json=sp).status_code == 409
    assert client.get(url + "/A", headers=staff).json() == tao.json()
    for loc, ma in [
        ({"tu_khoa": "gỗ", "ma_loai_sp": "REF21"}, ["A"]),
        ({"tu_khoa": "gỗ", "ma_loai_sp": "SAI"}, []),
        ({"tu_khoa": "%"}, []),
        ({"gioi_han": 1, "bo_qua": 1}, ["SP21"]),
    ]:
        ds = client.get(url, headers=staff, params=loc).json()
        assert [dong["ma_sp"] for dong in ds] == ma

    url += "/A"
    assert client.put(url, headers=staff, json={"don_gia": 1}).status_code == 403
    for sua in [
        {},
        {"ma_sp": "B"},
        {"ton_kho": 100},
        {"ten_sp": " "},
        {"don_gia": None},
        {"dang_kinh_doanh": 1},
    ]:
        assert client.put(url, headers=admin, json=sua).status_code == 422
    sua = {"don_gia": 55000, "dang_kinh_doanh": False}
    assert client.put(url, headers=admin, json=sua | {"ma_ncc": "SAI"}).status_code == 404
    assert client.get(url, headers=staff).json() == tao.json()
    assert client.put(url, headers=admin, json=sua).json() == tao.json() | sua
    assert client.get(url, headers=staff).json() == tao.json() | sua
    assert client.delete(url, headers=admin).status_code == 405
    assert client.get("/api/products?dang_kinh_doanh=false", headers=staff).json() == [
        tao.json() | sua
    ]


def test_nhap_kho_thu_cong_va_bao_cao_ton_thap(client):
    """Kiểm thử phân quyền, ràng buộc số lượng nhập, chống tràn số nguyên và API low-stock."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    nhap = "/api/products/SP21/restock"
    bao_cao = "/api/reports/low-stock"
    assert client.post(nhap, headers=staff, json={"so_luong": 1}).status_code == 403
    assert client.get(bao_cao + "?nguong=1", headers=staff).status_code == 403
    assert client.get(bao_cao + "?nguong=-1", headers=admin).status_code == 422
    assert client.get(bao_cao + "?nguong=0", headers=admin).json()[0]["ton_kho"] == 0
    for so_luong in [-1, 0, True, 1.5, "2", None, 2**31]:
        assert client.post(nhap, headers=admin, json={"so_luong": so_luong}).status_code == 422
    for sl, ton in [(2, 2), (3, 5)]:
        assert client.post(nhap, headers=admin, json={"so_luong": sl}).json()["ton_kho"] == ton
    assert client.post(nhap, headers=admin, json={"so_luong": 2**31 - 1}).status_code == 409
    for nguong, ket_qua in [(4, []), (5, [5]), (6, [5])]:
        ds = client.get(bao_cao, params={"nguong": nguong}, headers=admin).json()
        assert [dong["ton_kho"] for dong in ds] == ket_qua


def test_doi_gia_va_ngung_ban_giu_nguyen_lich_su_don_hang(client):
    """Đổi giá và ngừng kinh doanh sản phẩm không làm thay đổi đơn giá đã lưu trong đơn cũ."""
    with SessionLocal() as db:
        don = DonHang(ma_dh="DH01", ma_nv="NVSTAFF", thanh_tien=50000)
        don.chi_tiet.append(ChiTietDonHang(ma_sp="SP21", so_luong=1, don_gia=50000))
        db.add(don)
        db.commit()

    sua = {"dang_kinh_doanh": False, "don_gia": 60000}
    res = client.put("/api/products/SP21", headers=dang_nhap(client, "admin"), json=sua)
    assert res.status_code == 200
    assert res.json()["dang_kinh_doanh"] is False
    assert res.json()["don_gia"] == 60000
    with SessionLocal() as db:
        assert db.get(ChiTietDonHang, ("DH01", "SP21")).don_gia == 50000
        assert db.get(DonHang, "DH01").thanh_tien == 50000


def test_khoa_dong_for_update_khi_nhap_kho(client):
    """Xác minh dịch vụ nhập kho sinh câu lệnh SELECT ... FOR UPDATE trên dialect PostgreSQL."""
    with SessionLocal() as db:
        ds_sql: list[str] = []

        @event.listens_for(db, "do_orm_execute")
        def ghi_nhan_sql(trang_thai):
            ds_sql.append(str(trang_thai.statement.compile(dialect=dialect())))

        DichVuSanPham(db).nhap_kho("SP21", NhapKhoYeuCau(so_luong=1))
        assert "FOR UPDATE" in ds_sql[0]
