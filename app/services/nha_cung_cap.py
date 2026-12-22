"""Lớp dịch vụ xử lý nghiệp vụ quản lý nhà cung cấp (kế thừa DichVuCoSo)."""

from typing import override

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.nha_cung_cap import NhaCungCap
from app.schemas.nha_cung_cap import (
    NhaCungCapCapNhat,
    NhaCungCapPhanHoi,
    NhaCungCapTaoMoi,
    XoaNhaCungCapPhanHoi,
)
from app.services.base import DichVuCoSo


class DichVuNhaCungCap(DichVuCoSo):
    """Tra cứu, thêm, sửa và xóa nhà cung cấp."""

    def _tim_nha_cung_cap(self, ma_ncc: str) -> NhaCungCap:
        """Tìm nhà cung cấp theo khóa chính, báo 404 nếu không tồn tại."""
        nha_cung_cap = self._db.get(NhaCungCap, ma_ncc)
        if nha_cung_cap is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhà cung cấp có mã '{ma_ncc}'.")
        return nha_cung_cap

    @override
    def lay_danh_sach(
        self,
        tu_khoa: str | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[NhaCungCapPhanHoi]:
        """Lấy danh sách nhà cung cấp, hỗ trợ tìm theo mã, tên, SĐT, email hoặc địa chỉ."""
        cau_lenh = select(NhaCungCap)

        if tu_khoa and tu_khoa.strip():
            tu_khoa = tu_khoa.strip()
            cau_lenh = cau_lenh.where(
                or_(
                    NhaCungCap.ma_ncc.icontains(tu_khoa, autoescape=True),
                    NhaCungCap.ten_ncc.icontains(tu_khoa, autoescape=True),
                    NhaCungCap.sdt.icontains(tu_khoa, autoescape=True),
                    NhaCungCap.email.icontains(tu_khoa, autoescape=True),
                    NhaCungCap.dia_chi.icontains(tu_khoa, autoescape=True),
                )
            )

        cau_lenh = cau_lenh.order_by(NhaCungCap.ma_ncc).offset(bo_qua).limit(gioi_han)

        ds_ncc = []
        for nha_cung_cap in self._db.scalars(cau_lenh):
            phan_hoi = NhaCungCapPhanHoi.model_validate(nha_cung_cap)
            ds_ncc.append(phan_hoi)
        return ds_ncc

    @override
    def lay_theo_ma(self, ma: str) -> NhaCungCapPhanHoi:
        """Lấy thông tin chi tiết của một nhà cung cấp theo mã."""
        nha_cung_cap = self._tim_nha_cung_cap(ma)
        return NhaCungCapPhanHoi.model_validate(nha_cung_cap)

    def _luu_nha_cung_cap(self, nha_cung_cap: NhaCungCap) -> NhaCungCapPhanHoi:
        """Lưu nhà cung cấp và báo lỗi khi trùng mã hoặc số điện thoại."""
        # Ràng buộc UNIQUE vẫn bảo vệ dữ liệu khi hai người ghi cùng lúc.
        try:
            self._luu_thay_doi(nha_cung_cap)
        except IntegrityError as loi:
            if getattr(loi.orig, "sqlstate", None) != "23505":
                raise
            raise TrungDuLieu("Mã nhà cung cấp hoặc số điện thoại đã tồn tại.") from loi
        return NhaCungCapPhanHoi.model_validate(nha_cung_cap)

    def tao_moi(self, du_lieu: NhaCungCapTaoMoi) -> NhaCungCapPhanHoi:
        """Tạo nhà cung cấp từ dữ liệu đã được kiểm tra."""
        nha_cung_cap_moi = NhaCungCap(
            ma_ncc=du_lieu.ma_ncc,
            ten_ncc=du_lieu.ten_ncc,
            email=du_lieu.email,
            sdt=du_lieu.sdt,
            dia_chi=du_lieu.dia_chi,
            dang_hop_tac=du_lieu.dang_hop_tac,
        )
        self._db.add(nha_cung_cap_moi)
        return self._luu_nha_cung_cap(nha_cung_cap_moi)

    def cap_nhat(self, ma: str, du_lieu: NhaCungCapCapNhat) -> NhaCungCapPhanHoi:
        """Chỉ cập nhật các trường được gửi của nhà cung cấp."""
        nha_cung_cap = self._tim_nha_cung_cap(ma)

        # Gửi null để xóa giá trị tùy chọn, bỏ qua trường để giữ giá trị cũ.
        cac_truong_da_gui = du_lieu.model_fields_set
        if "ten_ncc" in cac_truong_da_gui:
            nha_cung_cap.ten_ncc = du_lieu.ten_ncc
        if "email" in cac_truong_da_gui:
            nha_cung_cap.email = du_lieu.email
        if "sdt" in cac_truong_da_gui:
            nha_cung_cap.sdt = du_lieu.sdt
        if "dia_chi" in cac_truong_da_gui:
            nha_cung_cap.dia_chi = du_lieu.dia_chi
        if "dang_hop_tac" in cac_truong_da_gui:
            nha_cung_cap.dang_hop_tac = du_lieu.dang_hop_tac

        return self._luu_nha_cung_cap(nha_cung_cap)

    def xoa(self, ma: str) -> XoaNhaCungCapPhanHoi:
        """Xóa nhà cung cấp nếu chưa có sản phẩm liên kết."""
        nha_cung_cap = self._tim_nha_cung_cap(ma)
        self._db.delete(nha_cung_cap)
        try:
            self._luu_thay_doi()
        except IntegrityError as loi:
            if getattr(loi.orig, "sqlstate", None) != "23503":
                raise
            raise LoiNghiepVu(
                f"Không thể xóa nhà cung cấp '{ma}' vì đang có sản phẩm liên kết.",
                ma_loi_http=409,
            ) from loi

        return XoaNhaCungCapPhanHoi(
            thong_bao="Đã xóa nhà cung cấp.",
            ma_ncc=ma,
        )
