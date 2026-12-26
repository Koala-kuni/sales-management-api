"""Kiểm tra FastAPI phục vụ giao diện cùng origin mà không thay đổi API nghiệp vụ."""


def test_giao_dien_va_tai_nguyen(client):
    trang = client.get("/")
    assert trang.status_code == 200
    assert 'lang="vi"' in trang.text
    assert "/ui/app.js" in trang.text
    assert "/ui/style.css" in trang.text
    for ten in ("app.js", "core.js", "manage.js", "pos.js", "reports.js",
                "style.css", "icons.svg", "store.svg"):
        tep = client.get("/ui/" + ten)
        assert tep.status_code == 200
        assert tep.content
    assert client.get("/api/health").json()["database"] == "connected"
    assert client.get("/docs").status_code == 200
    assert "/" not in client.get("/openapi.json").json()["paths"]
