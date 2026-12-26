"""Điểm khởi chạy ứng dụng FastAPI và đăng ký các router."""

from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import LoiNghiepVu
from app.database import get_db
from app.routers import auth as auth_router
from app.routers import don_hang as don_hang_router
from app.routers import khach_hang as khach_hang_router
from app.routers import loai_sp as loai_sp_router
from app.routers import nha_cung_cap as nha_cung_cap_router
from app.routers import nhan_vien as nhan_vien_router
from app.routers import san_pham as san_pham_router
from app.routers import tai_khoan as tai_khoan_router
from app.routers import ton_kho as ton_kho_router
from app.routers import bao_cao as bao_cao_router
from app.routers import kho as kho_router
from app.routers import import_excel as import_excel_router
from app.routers import xuat_bao_cao as xuat_bao_cao_router

app = FastAPI(
    title="Hệ thống API Quản lý Bán hàng và Tồn kho (IE221)",
    version="1.0.0",
)


@app.exception_handler(LoiNghiepVu)
async def xu_ly_loi_nghiep_vu(_: Request, loi: LoiNghiepVu) -> JSONResponse:
    """Bắt tập trung các Custom Exception và trả phản hồi JSON theo mã HTTP tương ứng."""
    noi_dung: dict[str, object] = {"detail": loi.thong_bao}
    if loi.du_lieu_bo_sung:
        noi_dung.update(loi.du_lieu_bo_sung)
    return JSONResponse(
        status_code=loi.ma_loi_http,
        content=noi_dung,
    )


app.include_router(auth_router.router)
app.include_router(nhan_vien_router.router)
app.include_router(tai_khoan_router.router)
app.include_router(khach_hang_router.router)
app.include_router(loai_sp_router.router)
app.include_router(nha_cung_cap_router.router)
app.include_router(san_pham_router.router)
app.include_router(ton_kho_router.router)
app.include_router(don_hang_router.router)
app.include_router(bao_cao_router.router)
app.include_router(kho_router.router)
app.include_router(import_excel_router.router)
app.include_router(xuat_bao_cao_router.router)

@app.get("/api/health", tags=["Kiểm tra hệ thống"])
def health_check(db: Session = Depends(get_db)) -> dict[str, object]:
    """Kiểm tra trạng thái máy chủ API, kết nối PostgreSQL và nhận diện môi trường chạy."""
    ket_qua = db.execute(text("SELECT 1")).scalar()
    return {
        "status": "ok",
        "database": "connected",
        "result": ket_qua,
        "environment": settings.APP_ENV,
        "superstore_import_enabled": settings.APP_ENV == "superstore",
        "peer_urls": {
            "demo": settings.DEMO_URL,
            "superstore": settings.SUPERSTORE_URL,
        },
    }


# Giao diện và API dùng chung origin. Giữ nguyên các đường dẫn /docs và /api.
frontend = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/ui", StaticFiles(directory=frontend), name="ui")


@app.get("/", include_in_schema=False)
def giao_dien() -> FileResponse:
    return FileResponse(frontend / "index.html")
