"""Lớp dịch vụ xử lý nghiệp vụ quản lý sản phẩm và tồn kho."""

from typing import override

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.loai_sp import LoaiSP
from app.models.nha_cung_cap import NhaCungCap
from app.models.san_pham import SanPham
from app.models.tai_khoan import TaiKhoan
from app.schemas.san_pham import (
    NhapKhoYeuCau,
    SanPhamCapNhat,
    SanPhamPhanHoi,
    SanPhamTaoMoi,
)
from app.services.base import DichVuCoSo
from app.services.kho import DichVuKho


class DichVuSanPham(DichVuCoSo):
    """Quản lý thông tin bán hàng, nhập kho và tra cứu tồn thấp."""

    def __init__(self, db: Session, tai_khoan: TaiKhoan | None = None) -> None:
        super().__init__(db)
        self._tai_khoan = tai_khoan
        self._dich_vu_kho = DichVuKho(db)

    @property
    def _ma_nv(self) -> str | None:
        return self._tai_khoan.ma_nv if self._tai_khoan is not None else None

    def _tim_san_pham(self, ma_sp: str, khoa_dong: bool = False) -> SanPham:
        """Tìm theo mã và khóa dòng khi cần đọc số tồn để nhập thêm hàng."""
        san_pham = self._db.get(SanPham, ma_sp, with_for_update=khoa_dong)
        if san_pham is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy sản phẩm có mã '{ma_sp}'.")
        return san_pham

    def _kiem_tra_lien_ket(self, ma_loai_sp: str, ma_ncc: str) -> None:
        """Kiểm tra loại sản phẩm và nhà cung cấp trước khi lưu."""
        if self._db.get(LoaiSP, ma_loai_sp) is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy loại sản phẩm '{ma_loai_sp}'.")
        if self._db.get(NhaCungCap, ma_ncc) is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhà cung cấp '{ma_ncc}'.")

    def _luu_san_pham(self, san_pham: SanPham) -> SanPhamPhanHoi:
        """Xử lý cả trường hợp dữ liệu liên quan thay đổi trong lúc lưu."""
        try:
            self._luu_thay_doi(san_pham)
        except IntegrityError as loi:
            ma_loi = getattr(loi.orig, "sqlstate", None)
            if ma_loi == "23505":
                raise TrungDuLieu("Mã sản phẩm đã tồn tại.") from loi
            if ma_loi == "23503":
                raise LoiNghiepVu(
                    "Loại sản phẩm hoặc nhà cung cấp không còn tồn tại.", ma_loi_http=409
                ) from loi
            raise
        return SanPhamPhanHoi.model_validate(san_pham)

    @override
    def lay_danh_sach(
        self,
        tu_khoa: str | None = None,
        ma_loai_sp: str | None = None,
        dang_kinh_doanh: bool | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[SanPhamPhanHoi]:
        """Tìm theo mã hoặc tên, lọc theo loại và trạng thái kinh doanh."""
        cau_lenh = select(SanPham)
        if tu_khoa and tu_khoa.strip():
            tu_khoa = tu_khoa.strip()
            cau_lenh = cau_lenh.where(
                or_(
                    SanPham.ma_sp.icontains(tu_khoa, autoescape=True),
                    SanPham.ten_sp.icontains(tu_khoa, autoescape=True),
                )
            )
        if ma_loai_sp is not None:
            cau_lenh = cau_lenh.where(SanPham.ma_loai_sp == ma_loai_sp)
        if dang_kinh_doanh is not None:
            cau_lenh = cau_lenh.where(SanPham.dang_kinh_doanh == dang_kinh_doanh)

        cau_lenh = cau_lenh.order_by(SanPham.ma_sp).offset(bo_qua).limit(gioi_han)
        ds_sp = []
        for san_pham in self._db.scalars(cau_lenh):
            ds_sp.append(SanPhamPhanHoi.model_validate(san_pham))
        return ds_sp

    @override
    def lay_theo_ma(self, ma: str) -> SanPhamPhanHoi:
        """Tra cứu chi tiết kể cả sản phẩm đã ngừng bán."""
        san_pham = self._tim_san_pham(ma)
        return SanPhamPhanHoi.model_validate(san_pham)

    def tao_moi(self, du_lieu: SanPhamTaoMoi) -> SanPhamPhanHoi:
        """Tạo sản phẩm mới và đồng thời ghi nhận tồn đầu trong cùng một giao dịch."""
        self._kiem_tra_lien_ket(du_lieu.ma_loai_sp, du_lieu.ma_ncc)
        san_pham_moi = SanPham(
            ma_sp=du_lieu.ma_sp,
            ten_sp=du_lieu.ten_sp,
            ma_loai_sp=du_lieu.ma_loai_sp,
            ma_ncc=du_lieu.ma_ncc,
            don_gia=du_lieu.don_gia,
            ton_kho=du_lieu.ton_kho,
            dang_kinh_doanh=du_lieu.dang_kinh_doanh,
        )
        try:
            self._db.add(san_pham_moi)
            # Flush trước để đảm bảo khóa ngoại ma_sp tồn tại và bắt sớm lỗi trùng mã
            self._db.flush()
            self._dich_vu_kho.ghi_nhan_ton_dau_cho_san_pham(
                san_pham=san_pham_moi,
                ma_nv=self._ma_nv,
                ghi_chu="Ghi nhận tồn đầu khi tạo sản phẩm mới",
            )
            return self._luu_san_pham(san_pham_moi)
        except IntegrityError as loi:
            self._db.rollback()
            ma_loi = getattr(loi.orig, "sqlstate", None)
            if ma_loi == "23505":
                raise TrungDuLieu("Mã sản phẩm đã tồn tại.") from loi
            if ma_loi == "23503":
                raise LoiNghiepVu(
                    "Loại sản phẩm hoặc nhà cung cấp không còn tồn tại.", ma_loi_http=409
                ) from loi
            raise
        except SQLAlchemyError:
            self._db.rollback()
            raise

    def cap_nhat(self, ma_sp: str, du_lieu: SanPhamCapNhat) -> SanPhamPhanHoi:
        """Sửa các trường được gửi, giữ sản phẩm ngừng bán để tra cứu lịch sử."""
        san_pham = self._tim_san_pham(ma_sp)
        if du_lieu.ma_loai_sp is not None or du_lieu.ma_ncc is not None:
            self._kiem_tra_lien_ket(
                du_lieu.ma_loai_sp or san_pham.ma_loai_sp,
                du_lieu.ma_ncc or san_pham.ma_ncc,
            )
        if du_lieu.ten_sp is not None:
            san_pham.ten_sp = du_lieu.ten_sp
        if du_lieu.ma_loai_sp is not None:
            san_pham.ma_loai_sp = du_lieu.ma_loai_sp
        if du_lieu.ma_ncc is not None:
            san_pham.ma_ncc = du_lieu.ma_ncc
        if du_lieu.don_gia is not None:
            san_pham.don_gia = du_lieu.don_gia
        if du_lieu.dang_kinh_doanh is not None:
            san_pham.dang_kinh_doanh = du_lieu.dang_kinh_doanh
        return self._luu_san_pham(san_pham)

    def nhap_kho(self, ma_sp: str, du_lieu: NhapKhoYeuCau) -> SanPhamPhanHoi:
        """Ủy quyền cập nhật kho và ghi nhật ký NHAP_THU_CONG cho DichVuKho dùng chung."""
        san_pham = self._dich_vu_kho.nhap_kho_thu_cong(
            ma_sp=ma_sp,
            so_luong=du_lieu.so_luong,
            ma_nv=self._ma_nv,
            ghi_chu=du_lieu.ghi_chu,
        )
        return SanPhamPhanHoi.model_validate(san_pham)

    def lay_ton_kho_thap(
        self,
        nguong: int,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[SanPhamPhanHoi]:
        """Liệt kê sản phẩm có tồn kho nhỏ hơn hoặc bằng ngưỡng, ít hàng nhất trước."""
        cau_lenh = (
            select(SanPham)
            .where(SanPham.ton_kho <= nguong)
            .order_by(SanPham.ton_kho, SanPham.ma_sp)
            .offset(bo_qua)
            .limit(gioi_han)
        )
        ds_sp = []
        for san_pham in self._db.scalars(cau_lenh):
            ds_sp.append(SanPhamPhanHoi.model_validate(san_pham))
        return ds_sp
