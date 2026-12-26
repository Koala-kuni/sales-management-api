"""Lớp dịch vụ tổng hợp Báo cáo kho (Xuất - Nhập - Tồn, Nhật ký chi tiết, Hàng dưới ngưỡng)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import override

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu
from app.core.thoi_gian import (
    chuan_hoa_utc,
    chuyen_sang_gio_nghiep_vu,
    kiem_tra_khoang_ngay,
    ngay_theo_gio_nghiep_vu,
)
from app.models.lich_su_kho import LichSuKho, LoaiGiaoDichKho, NguonTonDau
from app.models.loai_sp import LoaiSP
from app.models.san_pham import SanPham
from app.schemas.bao_cao_kho import (
    BaoCaoKhoPhanHoi,
    DongXuatNhapTonPhanHoi,
    TongHopXuatNhapTonPhanHoi,
)
from app.schemas.san_pham import SanPhamPhanHoi
from app.services.base import DichVuCoSo
from app.services.kho import DichVuKho


class DichVuBaoCaoKho(DichVuCoSo):
    """Tính toán báo cáo Xuất - Nhập - Tồn từ lịch sử kho bất biến, chống xuất sai khi thiếu dữ liệu."""

    @staticmethod
    def chuan_hoa_ds_ma_sp(
        ma_sp: str | None = None,
        ds_ma_sp: list[str] | None = None,
    ) -> list[str] | None:
        """Gộp bộ lọc mã sản phẩm từ dạng chuỗi phân tách phẩy hoặc danh sách tham số."""
        ket_qua: list[str] = []
        if ma_sp:
            for muc in ma_sp.split(","):
                sach = muc.strip()
                if sach and sach not in ket_qua:
                    ket_qua.append(sach)
        if ds_ma_sp:
            for item in ds_ma_sp:
                for muc in item.split(","):
                    sach = muc.strip()
                    if sach and sach not in ket_qua:
                        ket_qua.append(sach)
        return ket_qua or None

    @override
    def lay_danh_sach(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        ds_ma_sp: list[str] | None = None,
        nguong_ton_thap: int = 10,
    ) -> list[DongXuatNhapTonPhanHoi]:
        """Triển khai phương thức trừu tượng: trả về danh sách dòng Xuất - Nhập - Tồn."""
        bao_cao = self.tao_bao_cao_kho(
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            ds_ma_sp=ds_ma_sp,
            nguong_ton_thap=nguong_ton_thap,
        )
        return bao_cao.xuat_nhap_ton

    @override
    def lay_theo_ma(self, ma: str) -> DongXuatNhapTonPhanHoi:
        """Triển khai phương thức trừu tượng: trả về Xuất - Nhập - Tồn của riêng 1 sản phẩm."""
        bao_cao = self.tao_bao_cao_kho(ds_ma_sp=[ma])
        return bao_cao.xuat_nhap_ton[0]

    def tao_bao_cao_kho(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        ds_ma_sp: list[str] | None = None,
        nguong_ton_thap: int = 10,
    ) -> BaoCaoKhoPhanHoi:
        """Lập báo cáo kho đầy đủ theo múi giờ nghiệp vụ, phân biệt sản phẩm tạo mới vs có sẵn."""
        moc_bat_dau, moc_ket_thuc = kiem_tra_khoang_ngay(tu_ngay, den_ngay)

        # 1. Lấy danh sách sản phẩm trong phạm vi lọc
        cau_lenh_sp = (
            select(SanPham, LoaiSP.ten_loai_sp)
            .join(LoaiSP, LoaiSP.ma_loai_sp == SanPham.ma_loai_sp)
            .order_by(SanPham.ma_sp)
        )
        if ds_ma_sp:
            cau_lenh_sp = cau_lenh_sp.where(SanPham.ma_sp.in_(ds_ma_sp))

        ds_dong_sp = list(self._db.execute(cau_lenh_sp))
        if ds_ma_sp:
            da_tim_thay = {dong.SanPham.ma_sp for dong in ds_dong_sp}
            thieu_sp = [ma for ma in ds_ma_sp if ma not in da_tim_thay]
            if thieu_sp:
                raise KhongTimThayDuLieu(
                    f"Không tìm thấy sản phẩm trong bộ lọc: {', '.join(thieu_sp)}."
                )
        if not ds_dong_sp:
            raise LoiNghiepVu(
                "Chưa có sản phẩm nào trong hệ thống để lập báo cáo kho.",
                ma_loi_http=400,
            )

        ds_ma_trong_pham_vi = [dong.SanPham.ma_sp for dong in ds_dong_sp]

        # 2. Tìm bản ghi lịch sử ĐẦU TIÊN (thoi_gian, loai_giao_dich, nguon_ton_dau) của từng sản phẩm
        cau_lenh_dau = (
            select(
                LichSuKho.ma_sp,
                LichSuKho.thoi_gian,
                LichSuKho.loai_giao_dich,
                LichSuKho.nguon_ton_dau,
            )
            .where(LichSuKho.ma_sp.in_(ds_ma_trong_pham_vi))
            .order_by(
                LichSuKho.ma_sp.asc(),
                LichSuKho.thoi_gian.asc(),
                LichSuKho.ma_lich_su.asc(),
            )
        )
        ban_ghi_dau_theo_sp: dict[str, tuple[datetime, str, str | None]] = {}
        for ma_sp_row, ts_row, loai_row, nguon_row in self._db.execute(cau_lenh_dau):
            if ma_sp_row not in ban_ghi_dau_theo_sp:
                ban_ghi_dau_theo_sp[ma_sp_row] = (
                    chuan_hoa_utc(ts_row),
                    loai_row,
                    nguon_row,
                )

        # Trường hợp D: Sản phẩm chưa có bất kỳ bản ghi lịch sử nào -> không xuất báo cáo sai
        sp_thieu_lich_su = [
            ma for ma in ds_ma_trong_pham_vi if ma not in ban_ghi_dau_theo_sp
        ]
        if sp_thieu_lich_su:
            hien_thi = ", ".join(sp_thieu_lich_su[:10])
            hau_to = (
                f" (và {len(sp_thieu_lich_su) - 10} sản phẩm khác)"
                if len(sp_thieu_lich_su) > 10
                else ""
            )
            raise LoiNghiepVu(
                f"Không thể xuất báo cáo kho do thiếu lịch sử tồn đầu cho sản phẩm: {hien_thi}{hau_to}. "
                "Vui lòng khởi tạo tồn đầu trước khi lập báo cáo kho.",
                ma_loi_http=409,
                du_lieu_bo_sung={
                    "san_pham_thieu_lich_su": sp_thieu_lich_su,
                    "goi_y": "Gọi POST /api/inventory/init-opening-stock hoặc chạy script khởi tạo tồn đầu.",
                },
            )

        # Phân biệt sản phẩm tạo mới thực sự (TAO_MOI_SP) với sản phẩm có sẵn (HE_THONG / TU_DONG / dữ liệu cũ NULL)
        sp_tao_moi: set[str] = set()
        moc_co_san: list[datetime] = []
        for ma_sp_item, (ts_dau, loai_dau, nguon_dau) in ban_ghi_dau_theo_sp.items():
            if (
                loai_dau == LoaiGiaoDichKho.TON_DAU.value
                and nguon_dau == NguonTonDau.TAO_MOI_SP.value
            ):
                sp_tao_moi.add(ma_sp_item)
            else:
                moc_co_san.append(ts_dau)

        # Kiểm tra mốc đủ dữ liệu cho nhóm sản phẩm có sẵn (không bị ảnh hưởng bởi SP mới tạo sau kỳ!)
        if moc_co_san:
            moc_du_lieu_som_nhat = max(moc_co_san)
            ngay_som_nhat = ngay_theo_gio_nghiep_vu(moc_du_lieu_som_nhat)
            ts_hien_thi = chuyen_sang_gio_nghiep_vu(moc_du_lieu_som_nhat).strftime(
                "%Y-%m-%d %H:%M:%S %Z"
            )
            if den_ngay is not None and den_ngay < ngay_som_nhat:
                raise LoiNghiepVu(
                    f"Thiếu lịch sử kho cho kỳ kết thúc ngày {den_ngay.isoformat()}. "
                    f"Thời điểm sớm nhất có đủ dữ liệu là {ngay_som_nhat.isoformat()} ({ts_hien_thi}).",
                    ma_loi_http=400,
                    du_lieu_bo_sung={
                        "ngay_som_nhat": ngay_som_nhat.isoformat(),
                        "thoi_diem_som_nhat": moc_du_lieu_som_nhat.isoformat(),
                    },
                )
            if tu_ngay is not None and tu_ngay < ngay_som_nhat:
                raise LoiNghiepVu(
                    f"Thiếu lịch sử tồn đầu kỳ cho ngày bắt đầu {tu_ngay.isoformat()}. "
                    f"Thời điểm sớm nhất có đủ dữ liệu là {ngay_som_nhat.isoformat()} ({ts_hien_thi}).",
                    ma_loi_http=400,
                    du_lieu_bo_sung={
                        "ngay_som_nhat": ngay_som_nhat.isoformat(),
                        "thoi_diem_som_nhat": moc_du_lieu_som_nhat.isoformat(),
                    },
                )
        else:
            moc_du_lieu_som_nhat = min(
                ts_dau for ts_dau, _, _ in ban_ghi_dau_theo_sp.values()
            )

        # Trường hợp C: Loại sản phẩm tạo mới (TAO_MOI_SP) có thời điểm tạo SAU ngày kết thúc kỳ
        ds_dong_sp_trong_ky = []
        for dong_sp in ds_dong_sp:
            ma_sp_item = dong_sp.SanPham.ma_sp
            if ma_sp_item in sp_tao_moi and moc_ket_thuc is not None:
                ts_tao_sp = ban_ghi_dau_theo_sp[ma_sp_item][0]
                if ts_tao_sp >= moc_ket_thuc:
                    continue
            ds_dong_sp_trong_ky.append(dong_sp)

        ds_ma_hieu_luc = [dong.SanPham.ma_sp for dong in ds_dong_sp_trong_ky]

        # 3. Xác định tồn đầu kỳ từ lịch sử ngay trước moc_bat_dau (nếu có tu_ngay)
        ton_truoc_ky_theo_sp: dict[str, int] = {}
        if moc_bat_dau is not None and ds_ma_hieu_luc:
            cau_lenh_truoc_ky = (
                select(LichSuKho.ma_sp, LichSuKho.ton_sau)
                .where(
                    LichSuKho.ma_sp.in_(ds_ma_hieu_luc),
                    LichSuKho.thoi_gian < moc_bat_dau,
                )
                .order_by(
                    LichSuKho.ma_sp.asc(),
                    LichSuKho.thoi_gian.asc(),
                    LichSuKho.ma_lich_su.asc(),
                )
            )
            for ma_sp_dong, ton_sau_dong in self._db.execute(cau_lenh_truoc_ky):
                ton_truoc_ky_theo_sp[ma_sp_dong] = int(ton_sau_dong)

        # 4. Truy vấn toàn bộ nhật ký kho trong kỳ cho các sản phẩm thuộc kỳ báo cáo
        ds_giao_dich_trong_ky: list[LichSuKho] = []
        if ds_ma_hieu_luc:
            cau_lenh_trong_ky = (
                select(LichSuKho)
                .options(joinedload(LichSuKho.san_pham), joinedload(LichSuKho.nhan_vien))
                .where(LichSuKho.ma_sp.in_(ds_ma_hieu_luc))
                .order_by(LichSuKho.thoi_gian.asc(), LichSuKho.ma_lich_su.asc())
            )
            if moc_bat_dau is not None:
                cau_lenh_trong_ky = cau_lenh_trong_ky.where(LichSuKho.thoi_gian >= moc_bat_dau)
            if moc_ket_thuc is not None:
                cau_lenh_trong_ky = cau_lenh_trong_ky.where(LichSuKho.thoi_gian < moc_ket_thuc)

            ds_giao_dich_trong_ky = list(self._db.scalars(cau_lenh_trong_ky).unique())

        gd_theo_sp: dict[str, list[LichSuKho]] = defaultdict(list)
        for gd in ds_giao_dich_trong_ky:
            gd_theo_sp[gd.ma_sp].append(gd)

        # 5. Tổng hợp bảng Xuất - Nhập - Tồn theo công thức bắt buộc
        ds_xnt: list[DongXuatNhapTonPhanHoi] = []
        tong_dau = 0
        tong_nhap = 0
        tong_xuat = 0
        tong_hoan = 0
        tong_dc = 0
        tong_cuoi = 0

        for dong_sp in ds_dong_sp_trong_ky:
            sp = dong_sp.SanPham
            ten_loai = dong_sp.ten_loai_sp
            cac_gd = gd_theo_sp.get(sp.ma_sp, [])

            ton_truoc_ky = ton_truoc_ky_theo_sp.get(sp.ma_sp)
            ton_dau: int | None = ton_truoc_ky
            nhap = 0
            xuat_ban = 0
            hoan_huy = 0
            dieu_chinh = 0

            for gd in cac_gd:
                loai = LoaiGiaoDichKho(gd.loai_giao_dich)
                if loai == LoaiGiaoDichKho.TON_DAU:
                    # Trường hợp B: SP tạo mới (TAO_MOI_SP) trong kỳ có tu_ngay -> tồn đầu kỳ = 0,
                    # tồn khởi tạo ghi vào phần tăng kho (nhap), không cộng trùng tồn đầu.
                    # Trường hợp E: Tồn đầu Superstore (HE_THONG/TU_DONG/NULL cũ) luôn nằm ở ton_dau.
                    if (
                        tu_ngay is not None
                        and ton_truoc_ky is None
                        and gd.nguon_ton_dau == NguonTonDau.TAO_MOI_SP.value
                    ):
                        ton_dau = 0
                        nhap += gd.so_luong_thay_doi
                    elif ton_dau is None:
                        ton_dau = gd.ton_sau
                    else:
                        ton_dau += gd.so_luong_thay_doi
                elif loai in (LoaiGiaoDichKho.NHAP_THU_CONG, LoaiGiaoDichKho.NHAP_EXCEL):
                    nhap += gd.so_luong_thay_doi
                elif loai == LoaiGiaoDichKho.BAN_HANG:
                    xuat_ban += abs(gd.so_luong_thay_doi)
                elif loai == LoaiGiaoDichKho.HOAN_HUY_DON:
                    hoan_huy += gd.so_luong_thay_doi
                elif loai == LoaiGiaoDichKho.DIEU_CHINH:
                    dieu_chinh += gd.so_luong_thay_doi

            if ton_dau is None:
                ton_dau = cac_gd[0].ton_truoc if cac_gd else 0

            ton_cuoi = ton_dau + nhap - xuat_ban + hoan_huy + dieu_chinh

            ds_xnt.append(
                DongXuatNhapTonPhanHoi(
                    ma_sp=sp.ma_sp,
                    ten_sp=sp.ten_sp,
                    ma_loai_sp=sp.ma_loai_sp,
                    ten_loai_sp=ten_loai,
                    ton_dau=ton_dau,
                    nhap=nhap,
                    xuat_ban=xuat_ban,
                    hoan_huy=hoan_huy,
                    dieu_chinh=dieu_chinh,
                    ton_cuoi=ton_cuoi,
                )
            )
            tong_dau += ton_dau
            tong_nhap += nhap
            tong_xuat += xuat_ban
            tong_hoan += hoan_huy
            tong_dc += dieu_chinh
            tong_cuoi += ton_cuoi

        # 6. Danh sách hàng dưới ngưỡng theo tồn cuối kỳ (không sửa SanPham.ton_kho trong DB)
        ton_cuoi_theo_sp = {dong.ma_sp: dong.ton_cuoi for dong in ds_xnt}
        hang_duoi_nguong = [
            SanPhamPhanHoi(
                ma_sp=dong_sp.SanPham.ma_sp,
                ten_sp=dong_sp.SanPham.ten_sp,
                ma_loai_sp=dong_sp.SanPham.ma_loai_sp,
                ma_ncc=dong_sp.SanPham.ma_ncc,
                don_gia=int(round(dong_sp.SanPham.don_gia)),
                ton_kho=ton_cuoi_theo_sp[dong_sp.SanPham.ma_sp],
                dang_kinh_doanh=bool(dong_sp.SanPham.dang_kinh_doanh),
            )
            for dong_sp in sorted(
                ds_dong_sp_trong_ky,
                key=lambda d: (ton_cuoi_theo_sp[d.SanPham.ma_sp], d.SanPham.ma_sp),
            )
            if ton_cuoi_theo_sp[dong_sp.SanPham.ma_sp] <= nguong_ton_thap
        ]

        nhat_ky_phan_hoi = [
            DichVuKho._chuyen_sang_phan_hoi(gd) for gd in ds_giao_dich_trong_ky
        ]

        return BaoCaoKhoPhanHoi(
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            ds_ma_sp=ds_ma_sp,
            nguong_ton_thap=nguong_ton_thap,
            moc_du_lieu_som_nhat=moc_du_lieu_som_nhat,
            xuat_nhap_ton=ds_xnt,
            tong_hop=TongHopXuatNhapTonPhanHoi(
                ton_dau=tong_dau,
                nhap=tong_nhap,
                xuat_ban=tong_xuat,
                hoan_huy=tong_hoan,
                dieu_chinh=tong_dc,
                ton_cuoi=tong_cuoi,
            ),
            nhat_ky_chi_tiet=nhat_ky_phan_hoi,
            hang_duoi_nguong=hang_duoi_nguong,
        )
