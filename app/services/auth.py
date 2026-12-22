"""Lớp dịch vụ (Service) xử lý nghiệp vụ đăng ký và đăng nhập tài khoản."""

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import KhongTimThayDuLieu, LoiXacThuc, TrungDuLieu
from app.core.security import bam_mat_khau, kiem_tra_mat_khau, tao_access_token
from app.models.nhan_vien import NhanVien
from app.models.tai_khoan import TaiKhoan
from app.schemas.auth import (
    DangKyTaiKhoanYeuCau,
    DangNhapPhanHoi,
    DangNhapYeuCau,
    TaiKhoanPhanHoi,
)


class DichVuXacThuc:
    """Lớp xử lý nghiệp vụ xác thực người dùng theo mô hình OOP."""

    def __init__(self, db: Session) -> None:
        self._db = db

    @staticmethod
    def chuyen_doi_phan_hoi(tai_khoan: TaiKhoan) -> TaiKhoanPhanHoi:
        """Chuyển đổi đối tượng ORM TaiKhoan sang schema JSON an toàn."""
        return TaiKhoanPhanHoi(
            ma_tk=tai_khoan.ma_tk,
            ten_dang_nhap=tai_khoan.ten_dang_nhap,
            vai_tro=tai_khoan.vai_tro,
            dang_hoat_dong=tai_khoan.dang_hoat_dong,
            ma_nv=tai_khoan.ma_nv,
            ho_ten=tai_khoan.nhan_vien.ho_ten,
            chuc_vu=tai_khoan.nhan_vien.chuc_vu,
            ngay_tao=tai_khoan.ngay_tao,
        )

    def dang_ky_tai_khoan(self, du_lieu: DangKyTaiKhoanYeuCau) -> TaiKhoanPhanHoi:
        """Tạo tài khoản mới liên kết với một nhân viên đã tồn tại (chỉ Admin thực hiện)."""
        # 1. Kiểm tra nhân viên có tồn tại không
        nhan_vien = self._db.get(NhanVien, du_lieu.ma_nv)
        if nhan_vien is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhân viên có mã '{du_lieu.ma_nv}'.")

        # 2. Kiểm tra trùng mã tài khoản
        if self._db.get(TaiKhoan, du_lieu.ma_tk) is not None:
            raise TrungDuLieu(f"Mã tài khoản '{du_lieu.ma_tk}' đã tồn tại.")

        # 3. Kiểm tra trùng tên đăng nhập
        tk_trung_ten = self._db.execute(
            select(TaiKhoan).where(TaiKhoan.ten_dang_nhap == du_lieu.ten_dang_nhap)
        ).scalar_one_or_none()
        if tk_trung_ten is not None:
            raise TrungDuLieu(
                f"Tên đăng nhập '{du_lieu.ten_dang_nhap}' đã được sử dụng."
            )

        # 4. Kiểm tra nhân viên đã có tài khoản chưa (quan hệ 1-1)
        tk_trung_nv = self._db.execute(
            select(TaiKhoan).where(TaiKhoan.ma_nv == du_lieu.ma_nv)
        ).scalar_one_or_none()
        if tk_trung_nv is not None:
            raise TrungDuLieu(
                f"Nhân viên '{du_lieu.ma_nv}' đã có tài khoản đăng nhập."
            )

        # 5. Băm mật khẩu bằng Argon2 và lưu vào Neon
        tai_khoan_moi = TaiKhoan(
            ma_tk=du_lieu.ma_tk,
            ten_dang_nhap=du_lieu.ten_dang_nhap,
            mat_khau_bam=bam_mat_khau(du_lieu.mat_khau),
            vai_tro=du_lieu.vai_tro,
            dang_hoat_dong=True,
            ma_nv=du_lieu.ma_nv,
        )

        try:
            self._db.add(tai_khoan_moi)
            self._db.commit()
            self._db.refresh(tai_khoan_moi)
        except SQLAlchemyError as loi:
            self._db.rollback()
            raise loi

        tai_khoan_moi.nhan_vien = nhan_vien
        return self.chuyen_doi_phan_hoi(tai_khoan_moi)

    def dang_nhap(self, du_lieu: DangNhapYeuCau) -> DangNhapPhanHoi:
        """Xác thực thông tin đăng nhập, kiểm tra trạng thái và cấp phát JWT token."""
        cau_lenh = (
            select(TaiKhoan)
            .options(joinedload(TaiKhoan.nhan_vien))
            .where(TaiKhoan.ten_dang_nhap == du_lieu.ten_dang_nhap)
        )
        tai_khoan = self._db.execute(cau_lenh).scalar_one_or_none()

        if tai_khoan is None or not kiem_tra_mat_khau(
            du_lieu.mat_khau, tai_khoan.mat_khau_bam
        ):
            raise LoiXacThuc("Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not tai_khoan.is_hoat_dong():
            raise LoiXacThuc("Tài khoản đã bị khóa, vui lòng liên hệ quản trị viên.")

        if tai_khoan.nhan_vien is None or not tai_khoan.nhan_vien.is_dang_lam_viec():
            raise LoiXacThuc("Nhân viên đã ngừng làm việc, không thể đăng nhập.")

        token = tao_access_token(
            du_lieu={
                "sub": tai_khoan.ma_tk,
                "ma_nv": tai_khoan.ma_nv,
                "vai_tro": tai_khoan.vai_tro,
            }
        )

        return DangNhapPhanHoi(
            access_token=token,
            token_type="bearer",
            tai_khoan=self.chuyen_doi_phan_hoi(tai_khoan),
        )