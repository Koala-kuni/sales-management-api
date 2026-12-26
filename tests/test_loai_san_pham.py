"""Kiểm thử quản lý loại sản phẩm, cập nhật từng trường và ràng buộc CSDL PostgreSQL."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database import Base, SessionLocal
from app.schemas.loai_sp import LoaiSPCapNhat
from app.services.loai_sp import DichVuLoaiSP
from tests.helpers.auth import dang_nhap


def test_rang_buoc_khoa_ngoai_va_chi_muc_postgresql():
    """Biên dịch DDL PostgreSQL xác minh khóa ngoại ON DELETE RESTRICT và chỉ mục duy nhất."""
    pg = dialect()
    loai = Base.metadata.tables["loai_sp"]
    ncc = Base.metadata.tables["nha_cung_cap"]
    sp = Base.metadata.tables["san_pham"]
    sql = str(CreateTable(sp).compile(dialect=pg))
    assert "REFERENCES loai_sp (ma_loai_sp) ON DELETE RESTRICT" in sql
    assert "REFERENCES nha_cung_cap (ma_ncc) ON DELETE RESTRICT" in sql
    assert "UNIQUE (sdt)" in str(CreateTable(ncc).compile(dialect=pg))
    index = next(i for i in loai.indexes if i.unique)
    assert "regexp_replace" in str(CreateIndex(index).compile(dialect=pg))


def test_crud_va_cap_nhat_tung_truong_loai_san_pham(client):
    """Kiểm thử phân quyền, dữ liệu trùng/rỗng, cập nhật một phần, xóa ràng buộc và xóa hợp lệ loại SP."""
    admin = dang_nhap(client, "admin")
    staff = dang_nhap(client, "staff")
    url = "/api/categories"

    assert client.get(url).status_code == 401
    assert client.post(url, headers=staff, json={"ma_loai_sp": "LSP21", "ten_loai_sp": "Nội thất"}).status_code == 403
    assert client.post(url, headers=admin, json={"ma_loai_sp": "LSP21", "ten_loai_sp": "   "}).status_code == 422

    r_tao = client.post(
        url,
        headers=admin,
        json={"ma_loai_sp": "LSP21", "ten_loai_sp": "  Nội   thất  ", "mo_ta": "Bàn ghế"},
    )
    assert r_tao.status_code == 201
    assert r_tao.json()["ten_loai_sp"] == "Nội thất"

    # Trùng mã hoặc trùng tên chuẩn hóa khoảng trắng/hoa thường -> 409
    assert client.post(url, headers=admin, json={"ma_loai_sp": "LSP21", "ten_loai_sp": "Khác"}).status_code == 409
    assert client.post(url, headers=admin, json={"ma_loai_sp": "LSP22", "ten_loai_sp": "nội   THẤT"}).status_code == 409

    # Staff xem chi tiết & tìm kiếm
    assert client.get(url + "/LSP21", headers=staff).status_code == 200
    ds_tim = client.get(url, headers=staff, params={"tu_khoa": "LSP21", "gioi_han": 1}).json()
    assert len(ds_tim) == 1 and ds_tim[0]["ma_loai_sp"] == "LSP21"
    assert client.get(url, headers=staff, params={"gioi_han": 0}).status_code == 422

    # Cập nhật: phân quyền, cấm sửa mã, cấm body rỗng, tên null, cập nhật một phần, trùng tên
    assert client.put(url + "/LSP21", headers=staff, json={"mo_ta": "Mới"}).status_code == 403
    for payload_sai in [{"ma_loai_sp": "KHAC"}, {}, {"ten_loai_sp": None}]:
        assert client.put(url + "/LSP21", headers=admin, json=payload_sai).status_code == 422
    r_sua = client.put(url + "/LSP21", headers=admin, json={"mo_ta": "Bàn ghế văn phòng"})
    assert r_sua.status_code == 200
    assert r_sua.json()["ten_loai_sp"] == "Nội thất"
    assert r_sua.json()["mo_ta"] == "Bàn ghế văn phòng"
    assert client.put(url + "/LSP21", headers=admin, json={"ten_loai_sp": "Loại có liên kết"}).status_code == 409

    # Không xóa loại đang có sản phẩm (REF21), Staff không được xóa, Admin xóa loại chưa dùng
    assert client.delete(url + "/REF21", headers=admin).status_code == 409
    assert client.get(url + "/REF21", headers=staff).status_code == 200
    assert client.delete(url + "/LSP21", headers=staff).status_code == 403
    assert client.delete(url + "/LSP21", headers=admin).status_code == 200
    assert client.get(url + "/LSP21", headers=staff).status_code == 404

    # Kiểm tra tầng service: bỏ qua trường giữ giá trị cũ, truyền None xóa trường tùy chọn
    with SessionLocal() as db:
        loai = DichVuLoaiSP(db)
        loai.cap_nhat("REF21", LoaiSPCapNhat(mo_ta="Bàn và ghế"))
        kq = loai.cap_nhat("REF21", LoaiSPCapNhat(ten_loai_sp="Nội   thất"))
        assert kq.ten_loai_sp == "Nội thất"
        assert kq.mo_ta == "Bàn và ghế"
        assert loai.cap_nhat("REF21", LoaiSPCapNhat(mo_ta=None)).mo_ta is None
