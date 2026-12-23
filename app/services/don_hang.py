"""Lớp dịch vụ xử lý nghiệp vụ bán hàng và hoàn kho."""

from decimal import Decimal
from typing import override
from uuid import uuid4

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    KhongCoQuyenTruyCap,
    KhongTimThayDuLieu,
    LoiNghiepVu,
    TrungDuLieu,
)
from app.models.ctdh import ChiTietDonHang
from app.models.don_hang import DonHang
from app.models.khach_hang import KhachHang
from app.models.san_pham import SanPham
from app.models.tai_khoan import TaiKhoan
from app.schemas.don_hang import DonHangPhanHoi, DonHangTaoMoi, DonHangTomTat
from app.schemas.san_pham import TON_KHO_TOI_DA
from app.services.base import DichVuCoSo


class DichVuDonHang(DichVuCoSo):
    """Lập, tra cứu và hủy đơn theo quyền của tài khoản đăng nhập."""

    def __init__(self, db: Session, tai_khoan: TaiKhoan) -> None:
        """Dùng tài khoản do hệ thống xác thực để xác định nhân viên lập đơn."""
        super().__init__(db)
        self._tai_khoan = tai_khoan

    def _truy_van_don_hang(self) -> Select[tuple[DonHang]]:
        """Giới hạn phạm vi xem trước khi lọc theo mã hoặc phân trang."""
        cau_lenh = select(DonHang)
        if not self._tai_khoan.is_admin():
            cau_lenh = cau_lenh.where(DonHang.ma_nv == self._tai_khoan.ma_nv)
        return cau_lenh

    def _tim_don_hang(self, ma_dh: str, khoa_dong: bool = False) -> DonHang:
        """Trả về cùng lỗi 404 cho mã không tồn tại và mã ngoài phạm vi xem."""
        cau_lenh = self._truy_van_don_hang().where(DonHang.ma_dh == ma_dh)
        if khoa_dong:
            cau_lenh = cau_lenh.with_for_update().execution_options(populate_existing=True)
        don_hang = self._db.scalar(cau_lenh)
        if don_hang is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy đơn hàng '{ma_dh}'.")
        return don_hang

    @override
    def lay_danh_sach(
        self,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[DonHangTomTat]:
        """Liệt kê đơn mới nhất trước, bao gồm cả đơn đã hủy."""
        cau_lenh = (
            self._truy_van_don_hang()
            .order_by(DonHang.ngay_dh.desc(), DonHang.ma_dh.desc())
            .offset(bo_qua)
            .limit(gioi_han)
        )
        ds_don_hang = []
        for don_hang in self._db.scalars(cau_lenh):
            ds_don_hang.append(DonHangTomTat.model_validate(don_hang))
        return ds_don_hang

    @override
    def lay_theo_ma(self, ma: str) -> DonHangPhanHoi:
        """Đọc đơn giá từ chi tiết đơn, kể cả khi giá sản phẩm đã thay đổi."""
        don_hang = self._tim_don_hang(ma)
        return DonHangPhanHoi.model_validate(don_hang)

    def _gop_san_pham(self, du_lieu: DonHangTaoMoi) -> dict[str, int]:
        """Cộng số lượng của các dòng trùng mã trước khi kiểm tra tồn kho."""
        so_luong_theo_ma = {}
        for dong in du_lieu.chi_tiet:
            if dong.ma_sp not in so_luong_theo_ma:
                so_luong_theo_ma[dong.ma_sp] = 0
            so_luong_theo_ma[dong.ma_sp] += dong.so_luong
        return so_luong_theo_ma

    def _khoa_san_pham(self, ds_ma_sp: list[str]) -> list[SanPham]:
        """Khóa theo cùng thứ tự mã khi bán và khi hoàn kho để tránh chờ khóa chéo."""
        cau_lenh = (
            select(SanPham)
            .where(SanPham.ma_sp.in_(ds_ma_sp))
            .order_by(SanPham.ma_sp)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        ds_sp = list(self._db.scalars(cau_lenh))
        if len(ds_sp) != len(ds_ma_sp):
            raise KhongTimThayDuLieu("Có sản phẩm không tồn tại trong đơn hàng.")
        return ds_sp

    def _luu_don_hang(self, don_hang: DonHang) -> DonHangPhanHoi:
        """Đọc dữ liệu do CSDL sinh và kiểm tra phản hồi trước khi chốt giao dịch."""
        self._db.flush()
        self._db.refresh(don_hang)
        phan_hoi = DonHangPhanHoi.model_validate(don_hang)
        self._luu_thay_doi()
        return phan_hoi

    def tao_moi(self, du_lieu: DonHangTaoMoi) -> DonHangPhanHoi:
        """Ghi đơn, chi tiết và trừ tồn trong cùng một giao dịch."""
        try:
            if du_lieu.ma_kh is not None and self._db.get(KhachHang, du_lieu.ma_kh) is None:
                raise KhongTimThayDuLieu(f"Không tìm thấy khách hàng '{du_lieu.ma_kh}'.")

            so_luong_theo_ma = self._gop_san_pham(du_lieu)
            ds_sp = self._khoa_san_pham(list(so_luong_theo_ma))
            don_hang_moi = DonHang(
                ma_dh=du_lieu.ma_dh or "DH" + uuid4().hex[:18],
                ma_nv=self._tai_khoan.ma_nv,
                ma_kh=du_lieu.ma_kh,
                trang_thai="COMPLETED",
                thanh_tien=Decimal(0),
            )
            for san_pham in ds_sp:
                so_luong = so_luong_theo_ma[san_pham.ma_sp]
                if not san_pham.dang_kinh_doanh:
                    raise LoiNghiepVu(f"Sản phẩm '{san_pham.ma_sp}' đã ngừng bán.", 409)
                if so_luong > san_pham.ton_kho:
                    raise LoiNghiepVu(f"Sản phẩm '{san_pham.ma_sp}' không đủ hàng.", 409)
                chi_tiet = ChiTietDonHang(
                    ma_sp=san_pham.ma_sp,
                    so_luong=so_luong,
                    don_gia=san_pham.don_gia,
                )
                don_hang_moi.chi_tiet.append(chi_tiet)
                don_hang_moi.thanh_tien += so_luong * san_pham.don_gia
                san_pham.ton_kho -= so_luong

            # NUMERIC(18, 2) lưu tối đa 16 chữ số ở phần nguyên.
            if don_hang_moi.thanh_tien >= 10**16:
                raise LoiNghiepVu("Tổng tiền vượt giới hạn lưu trữ.", 409)
            self._db.add(don_hang_moi)
            return self._luu_don_hang(don_hang_moi)
        except IntegrityError as loi:
            self._db.rollback()
            ma_loi = getattr(loi.orig, "sqlstate", None)
            if ma_loi == "23505":
                raise TrungDuLieu("Mã đơn hàng đã tồn tại.") from loi
            if ma_loi == "23503":
                raise LoiNghiepVu("Dữ liệu liên kết đã thay đổi.", 409) from loi
            raise
        except (LoiNghiepVu, SQLAlchemyError, ValueError):
            self._db.rollback()
            raise

    def huy_don_hang(self, ma_dh: str) -> DonHangPhanHoi:
        """Chỉ Admin được hủy, hoàn kho đúng một lần và giữ lại lịch sử đơn."""
        if not self._tai_khoan.is_admin():
            raise KhongCoQuyenTruyCap("Chỉ Admin được hủy đơn hàng.")
        try:
            don_hang = self._tim_don_hang(ma_dh, khoa_dong=True)
            if don_hang.trang_thai != "COMPLETED":
                raise LoiNghiepVu("Đơn hàng đã hủy, không thể hoàn kho lần nữa.", 409)

            so_luong_theo_ma = {}
            for dong in don_hang.chi_tiet:
                so_luong_theo_ma[dong.ma_sp] = dong.so_luong
            ds_sp = self._khoa_san_pham(list(so_luong_theo_ma))
            for san_pham in ds_sp:
                ton_moi = san_pham.ton_kho + so_luong_theo_ma[san_pham.ma_sp]
                if ton_moi > TON_KHO_TOI_DA:
                    raise LoiNghiepVu("Hoàn hàng làm tồn kho vượt giới hạn lưu trữ.", 409)
                san_pham.ton_kho = ton_moi

            don_hang.trang_thai = "CANCELLED"
            don_hang.ngay_huy = func.now()
            return self._luu_don_hang(don_hang)
        except (LoiNghiepVu, SQLAlchemyError, ValueError):
            self._db.rollback()
            raise
