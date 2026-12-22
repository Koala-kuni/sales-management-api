"""Lớp dịch vụ xử lý nghiệp vụ quản lý loại sản phẩm (kế thừa DichVuCoSo)."""

from typing import override

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.loai_sp import LoaiSP
from app.schemas.loai_sp import (
    LoaiSPCapNhat,
    LoaiSPPhanHoi,
    LoaiSPTaoMoi,
    XoaLoaiSPPhanHoi,
)
from app.services.base import DichVuCoSo


class DichVuLoaiSP(DichVuCoSo):
    """Tra cứu, thêm, sửa và xóa loại sản phẩm."""

    def _tim_loai_sp(self, ma_loai_sp: str) -> LoaiSP:
        """Tìm loại sản phẩm theo khóa chính, báo 404 nếu không tồn tại."""
        loai_sp = self._db.get(LoaiSP, ma_loai_sp)
        if loai_sp is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy loại sản phẩm có mã '{ma_loai_sp}'.")
        return loai_sp

    @override
    def lay_danh_sach(
        self,
        tu_khoa: str | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[LoaiSPPhanHoi]:
        """Lấy danh sách loại sản phẩm, hỗ trợ tìm theo mã, tên hoặc mô tả."""
        cau_lenh = select(LoaiSP)

        if tu_khoa and tu_khoa.strip():
            tu_khoa = tu_khoa.strip()
            cau_lenh = cau_lenh.where(
                or_(
                    LoaiSP.ma_loai_sp.icontains(tu_khoa, autoescape=True),
                    LoaiSP.ten_loai_sp.icontains(tu_khoa, autoescape=True),
                    LoaiSP.mo_ta.icontains(tu_khoa, autoescape=True),
                )
            )

        cau_lenh = cau_lenh.order_by(LoaiSP.ma_loai_sp).offset(bo_qua).limit(gioi_han)

        ds_loai_sp = []
        for loai_sp in self._db.scalars(cau_lenh):
            phan_hoi = LoaiSPPhanHoi.model_validate(loai_sp)
            ds_loai_sp.append(phan_hoi)
        return ds_loai_sp

    @override
    def lay_theo_ma(self, ma: str) -> LoaiSPPhanHoi:
        """Lấy thông tin chi tiết của một loại sản phẩm theo mã."""
        loai_sp = self._tim_loai_sp(ma)
        return LoaiSPPhanHoi.model_validate(loai_sp)

    def _luu_loai_sp(self, loai_sp: LoaiSP) -> LoaiSPPhanHoi:
        """Lưu loại sản phẩm và báo lỗi khi trùng mã hoặc tên loại."""
        # Ràng buộc UNIQUE vẫn bảo vệ dữ liệu khi hai người ghi cùng lúc.
        try:
            self._luu_thay_doi(loai_sp)
        except IntegrityError as loi:
            if getattr(loi.orig, "sqlstate", None) != "23505":
                raise
            raise TrungDuLieu("Mã hoặc tên loại sản phẩm đã tồn tại.") from loi
        return LoaiSPPhanHoi.model_validate(loai_sp)

    def tao_moi(self, du_lieu: LoaiSPTaoMoi) -> LoaiSPPhanHoi:
        """Tạo loại sản phẩm từ dữ liệu đã được kiểm tra."""
        loai_sp_moi = LoaiSP(
            ma_loai_sp=du_lieu.ma_loai_sp,
            ten_loai_sp=du_lieu.ten_loai_sp,
            mo_ta=du_lieu.mo_ta,
        )
        self._db.add(loai_sp_moi)
        return self._luu_loai_sp(loai_sp_moi)

    def cap_nhat(self, ma: str, du_lieu: LoaiSPCapNhat) -> LoaiSPPhanHoi:
        """Chỉ cập nhật các trường được gửi của loại sản phẩm."""
        loai_sp = self._tim_loai_sp(ma)

        # Gửi null để xóa giá trị tùy chọn, bỏ qua trường để giữ giá trị cũ.
        cac_truong_da_gui = du_lieu.model_fields_set
        if "ten_loai_sp" in cac_truong_da_gui:
            loai_sp.ten_loai_sp = du_lieu.ten_loai_sp
        if "mo_ta" in cac_truong_da_gui:
            loai_sp.mo_ta = du_lieu.mo_ta

        return self._luu_loai_sp(loai_sp)

    def xoa(self, ma: str) -> XoaLoaiSPPhanHoi:
        """Xóa loại sản phẩm nếu chưa có sản phẩm liên kết."""
        loai_sp = self._tim_loai_sp(ma)
        self._db.delete(loai_sp)
        try:
            self._luu_thay_doi()
        except IntegrityError as loi:
            if getattr(loi.orig, "sqlstate", None) != "23503":
                raise
            raise LoiNghiepVu(
                f"Không thể xóa loại sản phẩm '{ma}' vì đang có sản phẩm liên kết.",
                ma_loi_http=409,
            ) from loi

        return XoaLoaiSPPhanHoi(
            thong_bao="Đã xóa loại sản phẩm.",
            ma_loai_sp=ma,
        )
