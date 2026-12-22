"""Lớp dịch vụ quản trị tài khoản đăng nhập (kế thừa DichVuCoSo)."""

from typing import override

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu
from app.core.security import bam_mat_khau
from app.models.tai_khoan import TaiKhoan
from app.schemas.auth import TaiKhoanPhanHoi
from app.services.auth import DichVuXacThuc
from app.services.base import DichVuCoSo


class DichVuTaiKhoan(DichVuCoSo):
    """Quản lý danh sách tài khoản, phân quyền vai trò, khóa/mở khóa và đặt lại mật khẩu."""

    def _tim_tai_khoan(self, ma_tk: str) -> TaiKhoan:
        """Tìm đối tượng ORM TaiKhoan kèm thông tin nhân viên, báo 404 nếu không tồn tại."""
        cau_lenh = (
            select(TaiKhoan)
            .options(joinedload(TaiKhoan.nhan_vien))
            .where(TaiKhoan.ma_tk == ma_tk)
        )
        tai_khoan = self._db.execute(cau_lenh).scalar_one_or_none()
        if tai_khoan is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy tài khoản có mã '{ma_tk}'.")
        return tai_khoan

    @override
    def lay_danh_sach(
        self,
        vai_tro: str | None = None,
        dang_hoat_dong: bool | None = None,
        tu_khoa: str | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[TaiKhoanPhanHoi]:
        """Lấy danh sách tài khoản có hỗ trợ lọc theo vai trò, trạng thái và tên đăng nhập."""
        cau_lenh = select(TaiKhoan).options(joinedload(TaiKhoan.nhan_vien))

        if vai_tro:
            cau_lenh = cau_lenh.where(TaiKhoan.vai_tro == vai_tro.upper())
        if dang_hoat_dong is not None:
            cau_lenh = cau_lenh.where(TaiKhoan.dang_hoat_dong == dang_hoat_dong)
        if tu_khoa:
            cau_lenh = cau_lenh.where(
                TaiKhoan.ten_dang_nhap.ilike(f"%{tu_khoa.strip()}%")
            )

        cau_lenh = cau_lenh.order_by(TaiKhoan.ma_tk).offset(bo_qua).limit(gioi_han)
        ds_tk = self._db.execute(cau_lenh).scalars().all()
        return [DichVuXacThuc.chuyen_doi_phan_hoi(tk) for tk in ds_tk]

    @override
    def lay_theo_ma(self, ma: str) -> TaiKhoanPhanHoi:
        """Lấy thông tin chi tiết một tài khoản theo ma_tk."""
        tai_khoan = self._tim_tai_khoan(ma)
        return DichVuXacThuc.chuyen_doi_phan_hoi(tai_khoan)

    def cap_nhat_vai_tro(
        self,
        ma_tk: str,
        vai_tro_moi: str,
        tai_khoan_hien_tai: TaiKhoan,
    ) -> TaiKhoanPhanHoi:
        """Cập nhật vai trò ADMIN / STAFF cho tài khoản (chặn Admin tự hạ quyền chính mình)."""
        tai_khoan = self._tim_tai_khoan(ma_tk)

        if tai_khoan.ma_tk == tai_khoan_hien_tai.ma_tk and vai_tro_moi != "ADMIN":
            raise LoiNghiepVu("Không thể tự hạ quyền ADMIN của chính tài khoản đang đăng nhập.")

        tai_khoan.vai_tro = vai_tro_moi
        self._luu_thay_doi(tai_khoan)
        return DichVuXacThuc.chuyen_doi_phan_hoi(tai_khoan)

    def cap_nhat_trang_thai(
        self,
        ma_tk: str,
        dang_hoat_dong: bool,
        tai_khoan_hien_tai: TaiKhoan,
    ) -> TaiKhoanPhanHoi:
        """Khóa hoặc mở khóa tài khoản đăng nhập."""
        tai_khoan = self._tim_tai_khoan(ma_tk)

        if tai_khoan.ma_tk == tai_khoan_hien_tai.ma_tk and not dang_hoat_dong:
            raise LoiNghiepVu("Không thể tự khóa tài khoản của chính mình.")

        if dang_hoat_dong and not tai_khoan.nhan_vien.is_dang_lam_viec():
            raise LoiNghiepVu(
                "Không thể mở khóa tài khoản vì nhân viên liên kết đã ngừng làm việc."
            )

        tai_khoan.dang_hoat_dong = dang_hoat_dong
        self._luu_thay_doi(tai_khoan)
        return DichVuXacThuc.chuyen_doi_phan_hoi(tai_khoan)

    def dat_lai_mat_khau(self, ma_tk: str, mat_khau_moi: str) -> TaiKhoanPhanHoi:
        """Admin đặt lại mật khẩu mới (băm Argon2) cho tài khoản."""
        tai_khoan = self._tim_tai_khoan(ma_tk)
        tai_khoan.mat_khau_bam = bam_mat_khau(mat_khau_moi)
        self._luu_thay_doi(tai_khoan)
        return DichVuXacThuc.chuyen_doi_phan_hoi(tai_khoan)