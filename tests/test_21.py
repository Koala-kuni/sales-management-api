"""Kiểm thử ràng buộc PostgreSQL và dịch vụ loại sản phẩm, nhà cung cấp."""

from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database import Base


def test_rang_buoc_postgresql():
    """Biên dịch các ràng buộc mà dịch vụ 2.1 dùng để nhận biết xung đột."""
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


def test_cap_nhat_tung_truong(client):
    """Trường bỏ qua giữ giá trị cũ, còn null xóa thông tin tùy chọn."""
    from app.database import SessionLocal
    from app.schemas.loai_sp import LoaiSPCapNhat
    from app.schemas.nha_cung_cap import NhaCungCapCapNhat
    from app.services.loai_sp import DichVuLoaiSP
    from app.services.nha_cung_cap import DichVuNhaCungCap

    with SessionLocal() as db:
        loai = DichVuLoaiSP(db)
        loai.cap_nhat("REF21", LoaiSPCapNhat(mo_ta="Bàn và ghế"))
        kq = loai.cap_nhat("REF21", LoaiSPCapNhat(ten_loai_sp="Nội   thất"))
        assert kq.ten_loai_sp == "Nội thất"
        assert kq.mo_ta == "Bàn và ghế"
        assert loai.cap_nhat("REF21", LoaiSPCapNhat(mo_ta=None)).mo_ta is None

        ncc = DichVuNhaCungCap(db)
        ncc.cap_nhat("REF21", NhaCungCapCapNhat(
            ten_ncc="An Phát", dia_chi="Hà Nội", email="an@example.com",
            sdt="0901234567", dang_hop_tac=False,
        ))
        ket_qua = ncc.cap_nhat("REF21", NhaCungCapCapNhat(dia_chi=None, sdt=None))
        assert ket_qua.ten_ncc == "An Phát"
        assert ket_qua.email == "an@example.com"
        assert ket_qua.dang_hop_tac is False
        assert ket_qua.dia_chi is None
        assert ket_qua.sdt is None