"""Tiện ích tạo dữ liệu nghiệp vụ mẫu phục vụ các bài kiểm thử tồn kho và báo cáo."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import text

from app.database import SessionLocal
from app.models import LichSuKho, LoaiGiaoDichKho, SanPham


def nap_sp_mau_pg(engine, ma_sp: str = "SP-E01", ton_kho: int = 10) -> None:
    """Chèn nhanh loại SP, nhà cung cấp và sản phẩm mẫu trực tiếp trên PostgreSQL schema thử nghiệm."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO loai_sp (ma_loai_sp, ten_loai_sp) VALUES ('LSP1', 'Loại 1') ON CONFLICT DO NOTHING"
            )
        )
        conn.execute(
            text(
                "INSERT INTO nha_cung_cap (ma_ncc, ten_ncc) VALUES ('NCC1', 'NCC 1') ON CONFLICT DO NOTHING"
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO san_pham (ma_sp, ten_sp, ma_loai_sp, ma_ncc, don_gia, ton_kho, dang_kinh_doanh)
                VALUES (:ma_sp, 'SP Test E01', 'LSP1', 'NCC1', 100000, :ton, TRUE)
                ON CONFLICT DO NOTHING
                """
            ),
            {"ma_sp": ma_sp, "ton": ton_kho},
        )


def tao_sp_truc_tiep_db(ma_sp: str, ton_kho: int) -> None:
    """Chèn trực tiếp sản phẩm vào bảng san_pham mà chưa có bản ghi lịch sử kho."""
    with SessionLocal() as db:
        db.add(
            SanPham(
                ma_sp=ma_sp,
                ten_sp=f"SP trực tiếp {ma_sp}",
                ma_loai_sp="REF21",
                ma_ncc="REF21",
                don_gia=Decimal("100000"),
                ton_kho=ton_kho,
            )
        )
        db.commit()


def tao_san_pham_va_lich_su_qua_khu() -> None:
    """Tạo 4 sản phẩm có tồn cuối ngày 01/12 khác tồn hiện tại ngày 02/12 để kiểm thử hàng dưới ngưỡng."""
    t1 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        cau_hinh = [
            ("SP_A", 5, 20, LoaiGiaoDichKho.NHAP_THU_CONG, 25),
            ("SP_B", 25, -20, LoaiGiaoDichKho.BAN_HANG, 5),
            ("SP_C", 10, 7, LoaiGiaoDichKho.NHAP_THU_CONG, 17),
            ("SP_D", 3, 30, LoaiGiaoDichKho.NHAP_THU_CONG, 33),
        ]
        for ma, ton_01, delta_02, loai_02, ton_hien_tai in cau_hinh:
            db.add(
                SanPham(
                    ma_sp=ma,
                    ten_sp=f"Sản phẩm {ma}",
                    ma_loai_sp="REF21",
                    ma_ncc="REF21",
                    don_gia=Decimal("100000"),
                    ton_kho=ton_hien_tai,
                )
            )
            db.flush()
            db.add(
                LichSuKho(
                    ma_sp=ma,
                    thoi_gian=t1,
                    ma_nv="NVADMIN",
                    loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
                    so_luong_thay_doi=ton_01,
                    ton_truoc=0,
                    ton_sau=ton_01,
                    ghi_chu="Tồn đầu 01/12",
                )
            )
            db.add(
                LichSuKho(
                    ma_sp=ma,
                    thoi_gian=t2,
                    ma_nv="NVADMIN",
                    loai_giao_dich=loai_02.value,
                    so_luong_thay_doi=delta_02,
                    ton_truoc=ton_01,
                    ton_sau=ton_hien_tai,
                    ghi_chu="Biến động 02/12",
                )
            )
        db.commit()
