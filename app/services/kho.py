"""Lớp dịch vụ kho dùng chung quản lý mọi biến động tồn kho và nhật ký lich_su_kho."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal, override

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu
from app.core.thoi_gian import chuan_hoa_utc, kiem_tra_khoang_ngay
from app.models.lich_su_kho import LichSuKho, LoaiGiaoDichKho, NguonTonDau
from app.models.san_pham import SanPham
from app.schemas.kho import (
    DieuChinhKhoPhanHoi,
    DieuChinhKhoYeuCau,
    KhoiTaoTonDauPhanHoi,
    LichSuKhoPhanHoi,
    TheKhoPhanHoi,
)
from app.schemas.san_pham import TON_KHO_TOI_DA
from app.services.base import DichVuCoSo


class DichVuKho(DichVuCoSo):
    """Tập trung toàn bộ logic khóa dòng, thay đổi tồn kho và ghi nhật ký bất biến."""

    @staticmethod
    def _chuyen_sang_phan_hoi(ban_ghi: LichSuKho) -> LichSuKhoPhanHoi:
        """Ánh xạ bản ghi ORM LichSuKho kèm tên sản phẩm và tên nhân viên (nếu có)."""
        return LichSuKhoPhanHoi(
            ma_lich_su=ban_ghi.ma_lich_su,
            ma_sp=ban_ghi.ma_sp,
            ten_sp=ban_ghi.san_pham.ten_sp if ban_ghi.san_pham is not None else None,
            thoi_gian=chuan_hoa_utc(ban_ghi.thoi_gian),
            ma_nv=ban_ghi.ma_nv,
            ten_nv=ban_ghi.nhan_vien.ho_ten if ban_ghi.nhan_vien is not None else None,
            loai_giao_dich=LoaiGiaoDichKho(ban_ghi.loai_giao_dich),
            nguon_ton_dau=NguonTonDau(ban_ghi.nguon_ton_dau)
            if ban_ghi.nguon_ton_dau is not None
            else None,
            so_luong_thay_doi=ban_ghi.so_luong_thay_doi,
            ton_truoc=ban_ghi.ton_truoc,
            ton_sau=ban_ghi.ton_sau,
            ma_dh=ban_ghi.ma_dh,
            ma_lo=ban_ghi.ma_lo,
            ghi_chu=ban_ghi.ghi_chu,
        )

    def khoa_san_pham(self, ma_sp: str) -> SanPham:
        """Khóa một dòng sản phẩm bằng SELECT FOR UPDATE trước khi đọc và sửa tồn kho."""
        san_pham = self._db.get(SanPham, ma_sp, with_for_update=True)
        if san_pham is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy sản phẩm có mã '{ma_sp}'.")
        return san_pham

    def khoa_nhieu_san_pham(self, ds_ma_sp: list[str]) -> list[SanPham]:
        """Khóa danh sách sản phẩm theo thứ tự mã tăng dần để tránh deadlock khi đồng thời."""
        ds_duy_nhat = sorted(set(ds_ma_sp))
        if not ds_duy_nhat:
            return []
        cau_lenh = (
            select(SanPham)
            .where(SanPham.ma_sp.in_(ds_duy_nhat))
            .order_by(SanPham.ma_sp)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        ds_sp = list(self._db.scalars(cau_lenh))
        if len(ds_sp) != len(ds_duy_nhat):
            da_tim_thay = {sp.ma_sp for sp in ds_sp}
            thieu = [ma for ma in ds_duy_nhat if ma not in da_tim_thay]
            raise KhongTimThayDuLieu(
                f"Không tìm thấy sản phẩm: {', '.join(thieu)}."
            )
        return ds_sp

    def ghi_nhan_ton_dau_cho_san_pham(
        self,
        san_pham: SanPham,
        ma_nv: str | None = None,
        ma_lo: str | None = None,
        ghi_chu: str | None = None,
        thoi_gian: datetime | None = None,
        nguon_ton_dau: NguonTonDau = NguonTonDau.TAO_MOI_SP,
    ) -> LichSuKho | None:
        """Ghi bản ghi TON_DAU trong giao dịch hiện tại nếu sản phẩm chưa có lịch sử."""
        da_co_lich_su = self._db.scalar(
            select(exists().where(LichSuKho.ma_sp == san_pham.ma_sp))
        )
        if da_co_lich_su:
            return None

        ban_ghi = LichSuKho(
            ma_sp=san_pham.ma_sp,
            thoi_gian=chuan_hoa_utc(thoi_gian) if thoi_gian is not None else datetime.now(timezone.utc),
            ma_nv=ma_nv,
            loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
            nguon_ton_dau=nguon_ton_dau.value,
            so_luong_thay_doi=san_pham.ton_kho,
            ton_truoc=0,
            ton_sau=san_pham.ton_kho,
            ma_dh=None,
            ma_lo=ma_lo,
            ghi_chu=ghi_chu or "Ghi nhận tồn đầu sản phẩm",
        )
        self._db.add(ban_ghi)
        return ban_ghi

    def thay_doi_ton_kho_trong_giao_dich(
        self,
        san_pham: SanPham,
        loai_giao_dich: LoaiGiaoDichKho,
        so_luong_thay_doi: int,
        ma_nv: str | None = None,
        ma_dh: str | None = None,
        ma_lo: str | None = None,
        ghi_chu: str | None = None,
        thoi_gian: datetime | None = None,
    ) -> LichSuKho:
        """Cập nhật SanPham.ton_kho và thêm LichSuKho trong cùng một transaction (chưa commit)."""
        if loai_giao_dich == LoaiGiaoDichKho.TON_DAU:
            raise LoiNghiepVu(
                "Không dùng thay_doi_ton_kho_trong_giao_dich cho loại TON_DAU.",
                ma_loi_http=400,
            )

        if loai_giao_dich in (
            LoaiGiaoDichKho.NHAP_THU_CONG,
            LoaiGiaoDichKho.NHAP_EXCEL,
            LoaiGiaoDichKho.HOAN_HUY_DON,
        ) and so_luong_thay_doi <= 0:
            raise LoiNghiepVu(
                f"Số lượng thay đổi cho giao dịch {loai_giao_dich.value} phải lớn hơn 0.",
                ma_loi_http=400,
            )

        if loai_giao_dich == LoaiGiaoDichKho.BAN_HANG and so_luong_thay_doi >= 0:
            raise LoiNghiepVu(
                "Số lượng thay đổi cho giao dịch BAN_HANG phải là số âm.",
                ma_loi_http=400,
            )

        if loai_giao_dich == LoaiGiaoDichKho.DIEU_CHINH and so_luong_thay_doi == 0:
            raise LoiNghiepVu(
                "Số lượng điều chỉnh tồn kho phải khác 0.",
                ma_loi_http=400,
            )

        # Lớp bảo vệ bổ sung chống hoàn kho hai lần cho cùng một đơn hàng và sản phẩm.
        if loai_giao_dich == LoaiGiaoDichKho.HOAN_HUY_DON and ma_dh is not None:
            da_hoan = self._db.scalar(
                select(
                    exists().where(
                        LichSuKho.ma_dh == ma_dh,
                        LichSuKho.ma_sp == san_pham.ma_sp,
                        LichSuKho.loai_giao_dich == LoaiGiaoDichKho.HOAN_HUY_DON.value,
                    )
                )
            )
            if da_hoan:
                raise LoiNghiepVu(
                    f"Đơn hàng '{ma_dh}' đã được hoàn kho cho sản phẩm '{san_pham.ma_sp}', không thể hoàn kho lần nữa.",
                    ma_loi_http=409,
                )

        ton_truoc = san_pham.ton_kho
        ton_sau = ton_truoc + so_luong_thay_doi

        if ton_sau < 0:
            raise LoiNghiepVu(
                f"Sản phẩm '{san_pham.ma_sp}' không đủ tồn kho (hiện có {ton_truoc}, cần giảm {abs(so_luong_thay_doi)}).",
                ma_loi_http=409,
            )
        if ton_sau > TON_KHO_TOI_DA:
            raise LoiNghiepVu(
                "Tồn kho vượt giới hạn lưu trữ.",
                ma_loi_http=409,
            )

        moc_thoi_gian = (
            chuan_hoa_utc(thoi_gian) if thoi_gian is not None else datetime.now(timezone.utc)
        )

        # Tự động ghi TON_DAU bằng số dư thực tế trước giao dịch nếu SP chưa có bất kỳ lịch sử nào.
        # Flush TON_DAU trước giao dịch chính để bảo đảm thứ tự (thoi_gian, ma_lich_su) trong cùng transaction.
        ban_ghi_ton_dau = self.ghi_nhan_ton_dau_cho_san_pham(
            san_pham=san_pham,
            ma_nv=None,
            ma_lo=None,
            ghi_chu="Tự động ghi nhận tồn đầu trước giao dịch kho đầu tiên",
            thoi_gian=moc_thoi_gian,
            nguon_ton_dau=NguonTonDau.TU_DONG,
        )
        if ban_ghi_ton_dau is not None:
            self._db.flush()

        san_pham.ton_kho = ton_sau
        ban_ghi = LichSuKho(
            ma_sp=san_pham.ma_sp,
            thoi_gian=moc_thoi_gian,
            ma_nv=ma_nv,
            loai_giao_dich=loai_giao_dich.value,
            so_luong_thay_doi=so_luong_thay_doi,
            ton_truoc=ton_truoc,
            ton_sau=ton_sau,
            ma_dh=ma_dh,
            ma_lo=ma_lo,
            ghi_chu=ghi_chu,
        )
        self._db.add(ban_ghi)
        return ban_ghi

    def nhap_kho_thu_cong(
        self,
        ma_sp: str,
        so_luong: int,
        ma_nv: str | None = None,
        ghi_chu: str | None = None,
    ) -> SanPham:
        """Khóa dòng sản phẩm, cộng tồn và ghi nhật ký NHAP_THU_CONG trong một transaction."""
        try:
            san_pham = self.khoa_san_pham(ma_sp)
            self.thay_doi_ton_kho_trong_giao_dich(
                san_pham=san_pham,
                loai_giao_dich=LoaiGiaoDichKho.NHAP_THU_CONG,
                so_luong_thay_doi=so_luong,
                ma_nv=ma_nv,
                ghi_chu=ghi_chu or "Nhập kho thủ công",
            )
            self._luu_thay_doi(san_pham)
            return san_pham
        except (LoiNghiepVu, SQLAlchemyError):
            self._db.rollback()
            raise

    def dieu_chinh_ton_kho(
        self,
        du_lieu: DieuChinhKhoYeuCau,
        ma_nv: str,
    ) -> DieuChinhKhoPhanHoi:
        """Điều chỉnh tồn kho sau kiểm kê và ghi nhật ký DIEU_CHINH kèm lý do."""
        try:
            san_pham = self.khoa_san_pham(du_lieu.ma_sp)
            ton_truoc = san_pham.ton_kho

            if du_lieu.ton_thuc_te is not None:
                so_luong_thay_doi = du_lieu.ton_thuc_te - ton_truoc
                if so_luong_thay_doi == 0:
                    raise LoiNghiepVu(
                        f"Tồn thực tế ({du_lieu.ton_thuc_te}) bằng tồn hiện tại ({ton_truoc}), không có chênh lệch để điều chỉnh.",
                        ma_loi_http=400,
                    )
            else:
                assert du_lieu.so_luong_dieu_chinh is not None
                so_luong_thay_doi = du_lieu.so_luong_dieu_chinh

            ban_ghi = self.thay_doi_ton_kho_trong_giao_dich(
                san_pham=san_pham,
                loai_giao_dich=LoaiGiaoDichKho.DIEU_CHINH,
                so_luong_thay_doi=so_luong_thay_doi,
                ma_nv=ma_nv,
                ghi_chu=du_lieu.ly_do,
            )
            self._db.flush()
            self._luu_thay_doi(ban_ghi)
            # Nạp quan hệ để trả về đầy đủ ten_sp và ten_nv
            ban_ghi_day_du = self._tim_ban_ghi_theo_ma(ban_ghi.ma_lich_su)
            return DieuChinhKhoPhanHoi(
                ma_sp=san_pham.ma_sp,
                ten_sp=san_pham.ten_sp,
                ton_truoc=ton_truoc,
                so_luong_thay_doi=so_luong_thay_doi,
                ton_sau=san_pham.ton_kho,
                giao_dich=self._chuyen_sang_phan_hoi(ban_ghi_day_du),
            )
        except (LoiNghiepVu, SQLAlchemyError):
            self._db.rollback()
            raise

    def khoi_tao_ton_dau_hang_loat(
        self,
        ma_nv: str | None = None,
        ghi_chu: str | None = None,
        thoi_gian: datetime | None = None,
    ) -> KhoiTaoTonDauPhanHoi:
        """Ghi nhận SanPham.ton_kho hiện tại làm TON_DAU cho sản phẩm chưa có lịch sử (idempotent)."""
        moc_thoi_gian = chuan_hoa_utc(thoi_gian) if thoi_gian is not None else datetime.now(timezone.utc)
        noi_dung_ghi_chu = ghi_chu or "Ghi nhận tồn đầu từ số dư hiện tại của hệ thống"
        try:
            ds_san_pham = list(
                self._db.scalars(select(SanPham).order_by(SanPham.ma_sp).with_for_update())
            )
            ds_da_co_lich_su = set(
                self._db.scalars(select(LichSuKho.ma_sp).distinct())
            )
            ds_da_co_ton_dau = set(
                self._db.scalars(
                    select(LichSuKho.ma_sp)
                    .where(LichSuKho.loai_giao_dich == LoaiGiaoDichKho.TON_DAU.value)
                    .distinct()
                )
            )
            so_moi = 0
            so_bo_qua = 0
            ds_thieu_ton_dau: list[str] = []
            for sp in ds_san_pham:
                if sp.ma_sp in ds_da_co_ton_dau:
                    so_bo_qua += 1
                    continue
                if sp.ma_sp in ds_da_co_lich_su:
                    # Đã có lịch sử cũ nhưng thiếu TON_DAU: tuyệt đối không ghi sai bằng tồn hiện tại
                    so_bo_qua += 1
                    ds_thieu_ton_dau.append(sp.ma_sp)
                    continue
                self._db.add(
                    LichSuKho(
                        ma_sp=sp.ma_sp,
                        thoi_gian=moc_thoi_gian,
                        ma_nv=ma_nv,
                        loai_giao_dich=LoaiGiaoDichKho.TON_DAU.value,
                        nguon_ton_dau=NguonTonDau.HE_THONG.value,
                        so_luong_thay_doi=sp.ton_kho,
                        ton_truoc=0,
                        ton_sau=sp.ton_kho,
                        ma_dh=None,
                        ma_lo=None,
                        ghi_chu=noi_dung_ghi_chu,
                    )
                )
                so_moi += 1

            self._luu_thay_doi()
            canh_bao: str | None = None
            if ds_thieu_ton_dau:
                canh_bao = (
                    f"Phát hiện {len(ds_thieu_ton_dau)} sản phẩm đã có lịch sử kho cũ nhưng thiếu bản ghi TON_DAU: "
                    f"{', '.join(ds_thieu_ton_dau[:10])}. "
                    "Hệ thống không sử dụng tồn hiện tại để ghi tồn đầu quá khứ; "
                    "cần đối chiếu ton_truoc của giao dịch đầu tiên trước khi bổ sung thủ công nếu cần."
                )
            return KhoiTaoTonDauPhanHoi(
                so_san_pham_da_khoi_tao=so_moi,
                so_san_pham_bo_qua=so_bo_qua,
                tong_san_pham=len(ds_san_pham),
                thoi_diem_khoi_tao=moc_thoi_gian,
                san_pham_thieu_ton_dau=ds_thieu_ton_dau,
                canh_bao=canh_bao,
            )
        except IntegrityError as loi:
            self._db.rollback()
            raise LoiNghiepVu(
                "Phát hiện xung đột khi khởi tạo tồn đầu, vui lòng thử lại.",
                ma_loi_http=409,
            ) from loi
        except SQLAlchemyError:
            self._db.rollback()
            raise

    def _tim_ban_ghi_theo_ma(self, ma_lich_su: int) -> LichSuKho:
        """Tìm chi tiết một dòng lịch sử kho kèm thông tin sản phẩm và nhân viên."""
        cau_lenh = (
            select(LichSuKho)
            .options(joinedload(LichSuKho.san_pham), joinedload(LichSuKho.nhan_vien))
            .where(LichSuKho.ma_lich_su == ma_lich_su)
        )
        ban_ghi = self._db.scalar(cau_lenh)
        if ban_ghi is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy bản ghi lịch sử kho #{ma_lich_su}.")
        return ban_ghi

    @override
    def lay_danh_sach(
        self,
        ma_sp: str | None = None,
        loai_giao_dich: LoaiGiaoDichKho | None = None,
        ma_nv: str | None = None,
        ma_dh: str | None = None,
        ma_lo: str | None = None,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        sap_xep: Literal["asc", "desc"] = "desc",
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[LichSuKhoPhanHoi]:
        """Tra cứu nhật ký biến động tồn kho theo nhiều bộ lọc kết hợp."""
        moc_bat_dau, moc_ket_thuc = kiem_tra_khoang_ngay(tu_ngay, den_ngay)

        cau_lenh = select(LichSuKho).options(
            joinedload(LichSuKho.san_pham), joinedload(LichSuKho.nhan_vien)
        )
        if ma_sp is not None:
            cau_lenh = cau_lenh.where(LichSuKho.ma_sp == ma_sp)
        if loai_giao_dich is not None:
            cau_lenh = cau_lenh.where(LichSuKho.loai_giao_dich == loai_giao_dich.value)
        if ma_nv is not None:
            cau_lenh = cau_lenh.where(LichSuKho.ma_nv == ma_nv)
        if ma_dh is not None:
            cau_lenh = cau_lenh.where(LichSuKho.ma_dh == ma_dh)
        if ma_lo is not None:
            cau_lenh = cau_lenh.where(LichSuKho.ma_lo == ma_lo)
        if moc_bat_dau is not None:
            cau_lenh = cau_lenh.where(LichSuKho.thoi_gian >= moc_bat_dau)
        if moc_ket_thuc is not None:
            cau_lenh = cau_lenh.where(LichSuKho.thoi_gian < moc_ket_thuc)

        if sap_xep == "asc":
            cau_lenh = cau_lenh.order_by(LichSuKho.thoi_gian.asc(), LichSuKho.ma_lich_su.asc())
        else:
            cau_lenh = cau_lenh.order_by(LichSuKho.thoi_gian.desc(), LichSuKho.ma_lich_su.desc())

        cau_lenh = cau_lenh.offset(bo_qua).limit(gioi_han)
        return [
            self._chuyen_sang_phan_hoi(dong)
            for dong in self._db.scalars(cau_lenh).unique()
        ]

    @override
    def lay_theo_ma(self, ma: str | int) -> LichSuKhoPhanHoi:
        """Xem chi tiết một bản ghi lịch sử kho theo khóa chính."""
        try:
            ma_so = int(ma)
        except (TypeError, ValueError) as loi:
            raise LoiNghiepVu("Mã lịch sử kho phải là số nguyên hợp lệ.", ma_loi_http=400) from loi
        return self._chuyen_sang_phan_hoi(self._tim_ban_ghi_theo_ma(ma_so))

    def lay_the_kho(
        self,
        ma_sp: str,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        loai_giao_dich: LoaiGiaoDichKho | None = None,
        bo_qua: int = 0,
        gioi_han: int = 100,
    ) -> TheKhoPhanHoi:
        """Trả về thẻ kho đầy đủ của một sản phẩm theo trình tự thời gian và tổng hợp số dư."""
        san_pham = self._db.get(SanPham, ma_sp)
        if san_pham is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy sản phẩm có mã '{ma_sp}'.")

        moc_bat_dau, moc_ket_thuc = kiem_tra_khoang_ngay(tu_ngay, den_ngay)

        # Lấy tồn đầu ngay trước kỳ (nếu có tu_ngay)
        ton_truoc_ky: int | None = None
        if moc_bat_dau is not None:
            ban_ghi_truoc_ky = self._db.scalar(
                select(LichSuKho)
                .where(LichSuKho.ma_sp == ma_sp, LichSuKho.thoi_gian < moc_bat_dau)
                .order_by(LichSuKho.thoi_gian.desc(), LichSuKho.ma_lich_su.desc())
                .limit(1)
            )
            if ban_ghi_truoc_ky is not None:
                ton_truoc_ky = ban_ghi_truoc_ky.ton_sau

        # Toàn bộ biến động trong kỳ (chưa lọc loại giao dịch để tổng hợp cân đối chính xác)
        cau_lenh_trong_ky = (
            select(LichSuKho)
            .options(joinedload(LichSuKho.san_pham), joinedload(LichSuKho.nhan_vien))
            .where(LichSuKho.ma_sp == ma_sp)
            .order_by(LichSuKho.thoi_gian.asc(), LichSuKho.ma_lich_su.asc())
        )
        if moc_bat_dau is not None:
            cau_lenh_trong_ky = cau_lenh_trong_ky.where(LichSuKho.thoi_gian >= moc_bat_dau)
        if moc_ket_thuc is not None:
            cau_lenh_trong_ky = cau_lenh_trong_ky.where(LichSuKho.thoi_gian < moc_ket_thuc)

        ds_toan_bo = list(self._db.scalars(cau_lenh_trong_ky).unique())

        ton_dau_ky = ton_truoc_ky
        tong_nhap = 0
        tong_xuat_ban = 0
        tong_hoan_huy = 0
        tong_dieu_chinh = 0

        for gd in ds_toan_bo:
            loai = LoaiGiaoDichKho(gd.loai_giao_dich)
            if loai == LoaiGiaoDichKho.TON_DAU:
                # Nếu đang xem theo khoảng ngày có tu_ngay và SP được tạo mới trong kỳ (TAO_MOI_SP)
                # thì tồn đầu kỳ = 0 và tồn khởi tạo được ghi vào phần tăng kho (tong_nhap).
                if (
                    tu_ngay is not None
                    and ton_truoc_ky is None
                    and gd.nguon_ton_dau == NguonTonDau.TAO_MOI_SP.value
                ):
                    ton_dau_ky = 0
                    tong_nhap += gd.so_luong_thay_doi
                elif ton_dau_ky is None:
                    ton_dau_ky = gd.ton_sau
                else:
                    ton_dau_ky += gd.so_luong_thay_doi
            elif loai in (LoaiGiaoDichKho.NHAP_THU_CONG, LoaiGiaoDichKho.NHAP_EXCEL):
                tong_nhap += gd.so_luong_thay_doi
            elif loai == LoaiGiaoDichKho.BAN_HANG:
                tong_xuat_ban += abs(gd.so_luong_thay_doi)
            elif loai == LoaiGiaoDichKho.HOAN_HUY_DON:
                tong_hoan_huy += gd.so_luong_thay_doi
            elif loai == LoaiGiaoDichKho.DIEU_CHINH:
                tong_dieu_chinh += gd.so_luong_thay_doi

        if ton_dau_ky is None and ds_toan_bo:
            ton_dau_ky = ds_toan_bo[0].ton_truoc

        ton_cuoi_ky = (
            ton_dau_ky + tong_nhap - tong_xuat_ban + tong_hoan_huy + tong_dieu_chinh
            if ton_dau_ky is not None
            else None
        )

        # Lọc hiển thị theo loai_giao_dich và phân trang nếu người dùng yêu cầu
        ds_hien_thi = ds_toan_bo
        if loai_giao_dich is not None:
            ds_hien_thi = [
                gd for gd in ds_toan_bo if gd.loai_giao_dich == loai_giao_dich.value
            ]
        tong_so_giao_dich = len(ds_hien_thi)
        trang_hien_thi = ds_hien_thi[bo_qua : bo_qua + gioi_han]

        return TheKhoPhanHoi(
            ma_sp=san_pham.ma_sp,
            ten_sp=san_pham.ten_sp,
            ton_hien_tai=san_pham.ton_kho,
            ton_dau_ky=ton_dau_ky,
            tong_nhap=tong_nhap,
            tong_xuat_ban=tong_xuat_ban,
            tong_hoan_huy=tong_hoan_huy,
            tong_dieu_chinh=tong_dieu_chinh,
            ton_cuoi_ky=ton_cuoi_ky,
            tong_so_giao_dich=tong_so_giao_dich,
            lich_su=[self._chuyen_sang_phan_hoi(gd) for gd in trang_hien_thi],
        )
