"""Kiểm thử quản lý nhà cung cấp: CRUD, ràng buộc trùng SĐT, cập nhật một phần và khóa ngoại."""

from __future__ import annotations

from app.database import SessionLocal
from app.schemas.nha_cung_cap import NhaCungCapCapNhat
from app.services.nha_cung_cap import DichVuNhaCungCap
from tests.helpers.auth import dang_nhap


def test_crud_va_cap_nhat_tung_truong_nha_cung_cap(client):
    """Kiểm thử toàn bộ luồng CRUD, phân quyền, ràng buộc trùng và cập nhật từng trường nhà cung cấp."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    url = "/api/suppliers"

    assert client.get(url).status_code == 401
    assert (
        client.post(
            url,
            headers=staff,
            json={"ma_ncc": "NCC21", "ten_ncc": "Việt An", "sdt": "0901112223"},
        ).status_code
        == 403
    )

    r_tao = client.post(
        url,
        headers=admin,
        json={"ma_ncc": "NCC21", "ten_ncc": "Việt An", "sdt": "0901112223"},
    )
    assert r_tao.status_code == 201
    assert r_tao.json()["dang_hop_tac"] is True

    # Trùng mã hoặc trùng số điện thoại -> 409
    assert client.post(url, headers=admin, json={"ma_ncc": "NCC21", "ten_ncc": "Khác"}).status_code == 409
    assert (
        client.post(
            url,
            headers=admin,
            json={"ma_ncc": "NCC22", "ten_ncc": "Khác", "sdt": "0901112223"},
        ).status_code
        == 409
    )

    # Tìm kiếm và cập nhật một phần
    ds_tim = client.get(url, headers=staff, params={"tu_khoa": "NCC21", "gioi_han": 1}).json()
    assert len(ds_tim) == 1 and ds_tim[0]["ma_ncc"] == "NCC21"
    assert client.put(url + "/NCC21", headers=staff, json={"dia_chi": "TP.HCM"}).status_code == 403
    r_sua = client.put(url + "/NCC21", headers=admin, json={"dia_chi": "TP.HCM"})
    assert r_sua.status_code == 200
    assert r_sua.json()["ten_ncc"] == "Việt An"
    assert r_sua.json()["sdt"] == "0901112223"
    assert r_sua.json()["dia_chi"] == "TP.HCM"
    # Trùng SĐT của REF21 khi cập nhật -> 409
    assert client.put(url + "/NCC21", headers=admin, json={"sdt": "0901112224"}).status_code == 409

    # Không xóa NCC đang có sản phẩm (REF21); Staff bị chặn; Admin xóa NCC chưa dùng
    assert client.delete(url + "/REF21", headers=admin).status_code == 409
    assert client.get(url + "/REF21", headers=staff).status_code == 200
    assert client.delete(url + "/NCC21", headers=staff).status_code == 403
    assert client.delete(url + "/NCC21", headers=admin).status_code == 200
    assert client.get(url + "/NCC21", headers=staff).status_code == 404

    # Kiểm tra tầng service: bỏ qua trường giữ giá trị cũ, truyền None xóa thông tin tùy chọn
    with SessionLocal() as db:
        ncc = DichVuNhaCungCap(db)
        ncc.cap_nhat(
            "REF21",
            NhaCungCapCapNhat(
                ten_ncc="An Phát",
                dia_chi="Hà Nội",
                email="an@example.com",
                sdt="0901234567",
                dang_hop_tac=False,
            ),
        )
        ket_qua = ncc.cap_nhat("REF21", NhaCungCapCapNhat(dia_chi=None, sdt=None))
        assert ket_qua.ten_ncc == "An Phát"
        assert ket_qua.email == "an@example.com"
        assert ket_qua.dang_hop_tac is False
        assert ket_qua.dia_chi is None
        assert ket_qua.sdt is None
