"""Lớp dịch vụ xử lý nghiệp vụ quản lý khách hàng (kế thừa DichVuCoSo)."""

from typing import override

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.khach_hang import KhachHang
from app.schemas.khach_hang import (
    KhachHangCapNhat,
    KhachHangPhanHoi,
    KhachHangTaoMoi,
    XoaKhachHangPhanHoi,
)
from app.services.base import DichVuCoSo


class DichVuKhachHang(DichVuCoSo):
    """Quản lý CRUD và tìm kiếm khách hàng."""

    def _tim_khach_hang(self, ma_kh: str) -> KhachHang:
        """Tìm đối tượng ORM KhachHang theo khóa chính, báo 404 nếu không tồn tại."""
        khach_hang = self._db.get(KhachHang, ma_kh)
        if khach_hang is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy khách hàng có mã '{ma_kh}'.")
        return khach_hang

    def _kiem_tra_trung_sdt(
        self,
        sdt: str | None,
        bo_qua_ma_kh: str | None = None,
    ) -> None:
        """Chỉ kiểm tra trùng số điện thoại khi người dùng có nhập giá trị khác None."""
        if not sdt:
            return
        cau_lenh = select(KhachHang).where(KhachHang.sdt == sdt)
        if bo_qua_ma_kh is not None:
            cau_lenh = cau_lenh.where(KhachHang.ma_kh != bo_qua_ma_kh)
        if self._db.execute(cau_lenh).scalar_one_or_none() is not None:
            raise TrungDuLieu(f"Số điện thoại '{sdt}' đã thuộc về một khách hàng khác.")

    @override
    def lay_danh_sach(
        self,
        tu_khoa: str | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[KhachHangPhanHoi]:
        """Lấy danh sách khách hàng, hỗ trợ tìm kiếm theo mã, tên, SĐT, email hoặc địa chỉ."""
        cau_lenh = select(KhachHang)

        if tu_khoa:
            mau = f"%{tu_khoa.strip()}%"
            cau_lenh = cau_lenh.where(
                or_(
                    KhachHang.ma_kh.ilike(mau),
                    KhachHang.ho_ten.ilike(mau),
                    KhachHang.sdt.ilike(mau),
                    KhachHang.email.ilike(mau),
                    KhachHang.dia_chi.ilike(mau),
                )
            )

        cau_lenh = cau_lenh.order_by(KhachHang.ma_kh).offset(bo_qua).limit(gioi_han)
        ds_kh = self._db.execute(cau_lenh).scalars().all()
        return [KhachHangPhanHoi.model_validate(kh) for kh in ds_kh]

    @override
    def lay_theo_ma(self, ma: str) -> KhachHangPhanHoi:
        """Lấy chi tiết một khách hàng theo ma_kh."""
        khach_hang = self._tim_khach_hang(ma)
        return KhachHangPhanHoi.model_validate(khach_hang)

    def tao_moi(self, du_lieu: KhachHangTaoMoi) -> KhachHangPhanHoi:
        """Thêm khách hàng mới, kiểm tra trùng ma_kh và trùng SĐT (nếu có)."""
        if self._db.get(KhachHang, du_lieu.ma_kh) is not None:
            raise TrungDuLieu(f"Mã khách hàng '{du_lieu.ma_kh}' đã tồn tại.")

        self._kiem_tra_trung_sdt(du_lieu.sdt)

        dia_chi_sach = du_lieu.dia_chi.strip() if du_lieu.dia_chi else None
        khach_hang_moi = KhachHang(
            ma_kh=du_lieu.ma_kh.strip(),
            ho_ten=du_lieu.ho_ten.strip(),
            sdt=du_lieu.sdt,
            email=du_lieu.email,
            dia_chi=dia_chi_sach or None,
        )
        self._db.add(khach_hang_moi)
        self._luu_thay_doi(khach_hang_moi)
        return KhachHangPhanHoi.model_validate(khach_hang_moi)

    def cap_nhat(self, ma_kh: str, du_lieu: KhachHangCapNhat) -> KhachHangPhanHoi:
        """Cập nhật thông tin khách hàng hiện có."""
        khach_hang = self._tim_khach_hang(ma_kh)
        du_lieu_sua = du_lieu.model_dump(exclude_unset=True)

        if "sdt" in du_lieu_sua:
            self._kiem_tra_trung_sdt(du_lieu_sua["sdt"], bo_qua_ma_kh=ma_kh)

        for ten_cot, gia_tri in du_lieu_sua.items():
            if isinstance(gia_tri, str):
                gia_tri = gia_tri.strip()
                if ten_cot == "dia_chi" and not gia_tri:
                    gia_tri = None
            setattr(khach_hang, ten_cot, gia_tri)

        self._luu_thay_doi(khach_hang)
        return KhachHangPhanHoi.model_validate(khach_hang)

    def xoa(self, ma_kh: str) -> XoaKhachHangPhanHoi:
        """Xóa khách hàng theo mã (chặn nếu khách hàng đã phát sinh đơn hàng)."""
        khach_hang = self._tim_khach_hang(ma_kh)
        self._db.delete(khach_hang)
        try:
            self._luu_thay_doi()
        except IntegrityError as loi:
            raise LoiNghiepVu(
                f"Không thể xóa khách hàng '{ma_kh}' vì đã có đơn hàng liên kết.",
                ma_loi_http=409,
            ) from loi

        return XoaKhachHangPhanHoi(
            thong_bao=f"Đã xóa khách hàng '{ma_kh}' thành công.",
            ma_kh=ma_kh,
        )