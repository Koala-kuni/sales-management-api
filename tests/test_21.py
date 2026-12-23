"""Gửi các yêu cầu Postman qua FastAPI TestClient, không cần mở cổng mạng."""

import json
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateTable, CreateIndex
from demo_21 import THU_MUC_GOC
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


def test_bo_yeu_cau(client):
    bo_thu = json.loads((THU_MUC_GOC / "postman/TV2_2_1.postman_collection.json").read_text(encoding="utf-8"))
    bien = {"baseUrl": ""}
    for muc in bo_thu["item"]:
        req = muc["request"]
        url = req["url"].replace("{{baseUrl}}", "")
        headers = {}
        for h in req["header"]:
            value = h["value"]
            for key, val in bien.items():
                value = value.replace("{{" + key + "}}", val)
            headers[h["key"]] = value
        raw = req.get("body", {}).get("raw")
        res = client.request(req["method"], url, headers=headers, content=raw)
        script = muc["event"][0]["script"]["exec"][0]
        expected = int(script.split("status(")[1].split(")")[0])
        print(muc["name"], res.status_code)
        assert res.status_code == expected, muc["name"]
        if url == "/api/auth/login":
            role = res.json()["tai_khoan"]["vai_tro"].lower()
            bien[role+"Token"] = res.json()["access_token"]
        elif url == "/docs":
            assert "SwaggerUIBundle" in res.text
        elif url == "/openapi.json":
            paths = res.json()["paths"]
            for path, key in [("categories", "ma_loai_sp"), ("suppliers", "ma_ncc")]:
                prefix = "/api/" + path
                assert {"get", "post"} <= paths[prefix].keys()
                assert {"get", "put", "delete"} <= paths[prefix + "/{" + key + "}"].keys()
        elif res.status_code == 201:
            if "categories" in url:
                assert res.json()["ten_loai_sp"] == "Nội thất"
            else:
                assert res.json()["dang_hop_tac"] is True
        elif res.status_code == 200 and req["method"] == "PUT":
            for key, val in json.loads(raw).items():
                assert res.json()[key] == val
            if "categories" in url:
                assert res.json()["ten_loai_sp"] == "Nội thất"
            else:
                assert res.json()["ten_ncc"] == "Việt An"
                assert res.json()["sdt"] == "0901112223"
        elif "?tu_khoa=" in url:
            assert len(res.json()) == 1
            key = "ma_loai_sp" if "categories" in url else "ma_ncc"
            assert res.json()[0][key] == url.split("tu_khoa=")[1].split("&")[0]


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
