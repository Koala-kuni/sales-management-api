"""Kiểm tra FastAPI phục vụ giao diện Mây POS cùng origin (port 8000) và không còn phụ thuộc port 8001."""


def test_giao_dien_va_tai_nguyen(client):
    trang = client.get("/")
    assert trang.status_code == 200
    assert 'lang="vi"' in trang.text
    assert "/ui/app.js" in trang.text
    assert "/ui/style.css" in trang.text
    assert "8001" not in trang.text

    noi_dung_js = {}
    for ten in ("app.js", "core.js", "manage.js", "pos.js", "reports.js",
                "style.css", "icons.svg", "store.svg"):
        tep = client.get("/ui/" + ten)
        assert tep.status_code == 200
        assert tep.content
        if ten.endswith((".js", ".css")):
            txt = tep.text
            noi_dung_js[ten] = txt
            assert "8001" not in txt, f"{ten} vẫn còn tham chiếu port 8001"
            assert "peer_urls" not in txt
            assert "superstore_import_enabled" not in txt
            assert "imports/templates" not in txt
            assert "imports/products/preview" not in txt
            assert "imports/restock/preview" not in txt

    assert "imports/superstore/preview" in noi_dung_js["reports.js"]
    assert "imports/superstore/" in noi_dung_js["reports.js"]

    health = client.get("/api/health").json()
    assert health == {"status": "ok", "database": "connected", "result": 1}
    assert client.get("/docs").status_code == 200
    assert "/" not in client.get("/openapi.json").json()["paths"]
