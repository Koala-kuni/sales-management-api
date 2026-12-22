"""Script khởi tạo dữ liệu mẫu cho phần TV1 (nhân viên, tài khoản Admin/Staff, khách hàng)."""

from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError

from app.core.security import bam_mat_khau
from app.database import SessionLocal, khoi_tao_csdl
from app.models.khach_hang import KhachHang
from app.models.nhan_vien import NhanVien
from app.models.tai_khoan import TaiKhoan


def tao_du_lieu_mau_tv1() -> None:
    """Tạo dữ liệu mẫu ban đầu nếu chưa tồn tại trên Neon."""
    khoi_tao_csdl()
    db = SessionLocal()

    try:
        # 1. Nhân viên mẫu (3 nhân viên: NV001 Admin, NV002 Staff, NV003 chưa có tài khoản để test /register)
        ds_nhan_vien = [
            NhanVien(
                ma_nv="NV001",
                ho_ten="Nguyễn Văn An",
                email="an.nv@superstore.vn",
                sdt="0901000001",
                chuc_vu="Quản trị hệ thống",
                luong_cb=Decimal("15000000"),
                dang_lam_viec=True,
            ),
            NhanVien(
                ma_nv="NV002",
                ho_ten="Trần Thị Bình",
                email="binh.tt@superstore.vn",
                sdt="0901000002",
                chuc_vu="Nhân viên bán hàng",
                luong_cb=Decimal("9000000"),
                dang_lam_viec=True,
            ),
            NhanVien(
                ma_nv="NV003",
                ho_ten="Lê Minh Cường",
                email="cuong.lm@superstore.vn",
                sdt="0901000003",
                chuc_vu="Nhân viên bán hàng",
                luong_cb=Decimal("8500000"),
                dang_lam_viec=True,
            ),
        ]
        for nv in ds_nhan_vien:
            if db.get(NhanVien, nv.ma_nv) is None:
                db.add(nv)
        db.flush()

        # 2. Tài khoản mẫu cho Admin và Staff
        ds_tai_khoan = [
            TaiKhoan(
                ma_tk="TK001",
                ten_dang_nhap="admin_01",
                mat_khau_bam=bam_mat_khau("Admin@123"),
                vai_tro="ADMIN",
                dang_hoat_dong=True,
                ma_nv="NV001",
            ),
            TaiKhoan(
                ma_tk="TK002",
                ten_dang_nhap="staff_01",
                mat_khau_bam=bam_mat_khau("Staff@123"),
                vai_tro="STAFF",
                dang_hoat_dong=True,
                ma_nv="NV002",
            ),
        ]
        for tk in ds_tai_khoan:
            if db.get(TaiKhoan, tk.ma_tk) is None:
                db.add(tk)

        # 3. Khách hàng mẫu để TV2 thử tạo đơn
        ds_khach_hang = [
            KhachHang(
                ma_kh="KH001",
                ho_ten="Phạm Gia Huy",
                sdt="0912345678",
                email="huy.pg@gmail.com",
                dia_chi="Thủ Đức, TP. Hồ Chí Minh",
            ),
            KhachHang(
                ma_kh="KH002",
                ho_ten="Khách lẻ tại quầy",
                sdt=None,
                email=None,
                dia_chi=None,
            ),
        ]
        for kh in ds_khach_hang:
            if db.get(KhachHang, kh.ma_kh) is None:
                db.add(kh)

        db.commit()
        print("Khởi tạo dữ liệu mẫu TV1 thành công!")
        print("- Admin: ten_dang_nhap='admin_01' | mat_khau='Admin@123'")
        print("- Staff: ten_dang_nhap='staff_01' | mat_khau='Staff@123'")
        print("- Nhân viên chưa có tài khoản (để test /register): ma_nv='NV003'")
    except SQLAlchemyError as loi:
        db.rollback()
        print(f"Lỗi khi tạo dữ liệu mẫu: {loi}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    tao_du_lieu_mau_tv1()