"""Lớp dịch vụ xử lý nghiệp vụ Báo cáo & Thống kê (kế thừa DichVuCoSo)."""

from collections import defaultdict
from datetime import date
from typing import Literal, override

from sqlalchemy import and_, case, extract, func, select

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu
from app.core.thoi_gian import (
    chuyen_sang_gio_nghiep_vu,
    kiem_tra_khoang_ngay,
    lay_ten_mui_gio_nghiep_vu,
)
from app.models.ctdh import ChiTietDonHang
from app.models.don_hang import DonHang
from app.models.loai_sp import LoaiSP
from app.models.nhan_vien import NhanVien
from app.models.san_pham import SanPham
from app.schemas.bao_cao import (
    BaoCaoDoanhThuPhanHoi,
    DoanhThuLoaiSPPhanHoi,
    DoanhThuTheoKyPhanHoi,
    HieuSuatNhanVienPhanHoi,
    SanPhamBanChayPhanHoi,
)
from app.services.base import DichVuCoSo


class DichVuBaoCao(DichVuCoSo):
    """Tổng hợp số liệu doanh thu, hiệu suất nhân viên, sản phẩm và loại sản phẩm."""

    @staticmethod
    def _tao_dieu_kien_ngay(
        tu_ngay: date | None,
        den_ngay: date | None,
    ) -> list[object]:
        """Kiểm tra khoảng ngày hợp lệ theo múi giờ nghiệp vụ (Asia/Ho_Chi_Minh) và tạo điều kiện lọc UTC."""
        moc_bat_dau, moc_ket_thuc = kiem_tra_khoang_ngay(tu_ngay, den_ngay)
        dieu_kien: list[object] = []
        if moc_bat_dau is not None:
            dieu_kien.append(DonHang.ngay_dh >= moc_bat_dau)
        if moc_ket_thuc is not None:
            dieu_kien.append(DonHang.ngay_dh < moc_ket_thuc)
        return dieu_kien

    @override
    def lay_danh_sach(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
    ) -> list[HieuSuatNhanVienPhanHoi]:
        """Triển khai phương thức trừu tượng: trả về bảng xếp hạng hiệu suất nhân viên."""
        return self.thong_ke_hieu_suat_nhan_vien(tu_ngay=tu_ngay, den_ngay=den_ngay)

    @override
    def lay_theo_ma(self, ma: str) -> HieuSuatNhanVienPhanHoi:
        """Triển khai phương thức trừu tượng: tra cứu hiệu suất của riêng một nhân viên."""
        ket_qua = self.thong_ke_hieu_suat_nhan_vien(ma_nv=ma)
        if not ket_qua:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhân viên có mã '{ma}'.")
        return ket_qua[0]

    def thong_ke_doanh_thu(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        nhom_theo: Literal["day", "month", "year"] = "month",
    ) -> BaoCaoDoanhThuPhanHoi:
        """Tổng hợp doanh thu các đơn COMPLETED và phân rã theo ngày/tháng/năm."""
        dieu_kien_ngay = self._tao_dieu_kien_ngay(tu_ngay, den_ngay)

        # 1. Thống kê tổng quan trong khoảng thời gian
        tong_hop = self._db.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (DonHang.trang_thai == "COMPLETED", DonHang.thanh_tien),
                            else_=0,
                        )
                    ),
                    0,
                ).label("tong_doanh_thu"),
                func.coalesce(
                    func.sum(case((DonHang.trang_thai == "COMPLETED", 1), else_=0)),
                    0,
                ).label("so_don_hoan_thanh"),
                func.coalesce(
                    func.sum(case((DonHang.trang_thai == "CANCELLED", 1), else_=0)),
                    0,
                ).label("so_don_da_huy"),
            ).where(*dieu_kien_ngay)
        ).one()

        tong_doanh_thu = int(round(tong_hop.tong_doanh_thu))
        so_don_hoan_thanh = int(tong_hop.so_don_hoan_thanh)
        so_don_da_huy = int(tong_hop.so_don_da_huy)
        gia_tri_trung_binh = (
            round(tong_doanh_thu / so_don_hoan_thanh) if so_don_hoan_thanh > 0 else 0
        )

        # 2. Chi tiết doanh thu đơn COMPLETED theo từng kỳ theo múi giờ nghiệp vụ (độc lập timezone session PG)
        dialect_name = self._db.bind.dialect.name if self._db.bind is not None else ""
        chi_tiet_theo_ky: list[DoanhThuTheoKyPhanHoi] = []

        if dialect_name == "postgresql":
            ten_mui_gio = lay_ten_mui_gio_nghiep_vu()
            thoi_gian_local = func.timezone(ten_mui_gio, DonHang.ngay_dh)
            nam = extract("year", thoi_gian_local)
            thang = extract("month", thoi_gian_local)
            ngay = extract("day", thoi_gian_local)

            if nhom_theo == "year":
                cac_cot_ky = [nam.label("nam")]
                nhom_cot = [nam]
            elif nhom_theo == "day":
                cac_cot_ky = [nam.label("nam"), thang.label("thang"), ngay.label("ngay")]
                nhom_cot = [nam, thang, ngay]
            else:
                cac_cot_ky = [nam.label("nam"), thang.label("thang")]
                nhom_cot = [nam, thang]

            cau_lenh_ky = (
                select(
                    *cac_cot_ky,
                    func.count(DonHang.ma_dh).label("so_don_hoan_thanh"),
                    func.coalesce(func.sum(DonHang.thanh_tien), 0).label("doanh_thu"),
                )
                .where(DonHang.trang_thai == "COMPLETED", *dieu_kien_ngay)
                .group_by(*nhom_cot)
                .order_by(*nhom_cot)
            )

            for dong in self._db.execute(cau_lenh_ky):
                if nhom_theo == "year":
                    nhan_ky = f"{int(dong.nam):04d}"
                elif nhom_theo == "day":
                    nhan_ky = f"{int(dong.nam):04d}-{int(dong.thang):02d}-{int(dong.ngay):02d}"
                else:
                    nhan_ky = f"{int(dong.nam):04d}-{int(dong.thang):02d}"

                chi_tiet_theo_ky.append(
                    DoanhThuTheoKyPhanHoi(
                        ky=nhan_ky,
                        so_don_hoan_thanh=int(dong.so_don_hoan_thanh),
                        doanh_thu=int(round(dong.doanh_thu)),
                    )
                )
        else:
            # SQLite trong unit test không hỗ trợ hàm timezone(tz, ts) -> chuyển múi giờ bằng zoneinfo
            cau_lenh_don = select(DonHang.ngay_dh, DonHang.thanh_tien).where(
                DonHang.trang_thai == "COMPLETED", *dieu_kien_ngay
            )
            gom_nhom: dict[str, list[int]] = defaultdict(lambda: [0, 0])
            for ngay_dh_raw, thanh_tien_raw in self._db.execute(cau_lenh_don):
                dt_local = chuyen_sang_gio_nghiep_vu(ngay_dh_raw)
                if nhom_theo == "year":
                    nhan_ky = f"{dt_local.year:04d}"
                elif nhom_theo == "day":
                    nhan_ky = f"{dt_local.year:04d}-{dt_local.month:02d}-{dt_local.day:02d}"
                else:
                    nhan_ky = f"{dt_local.year:04d}-{dt_local.month:02d}"
                gom_nhom[nhan_ky][0] += 1
                gom_nhom[nhan_ky][1] += int(round(thanh_tien_raw))

            for nhan_ky in sorted(gom_nhom):
                so_don_ky, dt_ky = gom_nhom[nhan_ky]
                chi_tiet_theo_ky.append(
                    DoanhThuTheoKyPhanHoi(
                        ky=nhan_ky,
                        so_don_hoan_thanh=so_don_ky,
                        doanh_thu=dt_ky,
                    )
                )

        return BaoCaoDoanhThuPhanHoi(
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            nhom_theo=nhom_theo,
            tong_doanh_thu=tong_doanh_thu,
            so_don_hoan_thanh=so_don_hoan_thanh,
            so_don_da_huy=so_don_da_huy,
            gia_tri_trung_binh_don=gia_tri_trung_binh,
            chi_tiet_theo_ky=chi_tiet_theo_ky,
        )

    def thong_ke_hieu_suat_nhan_vien(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        ma_nv: str | None = None,
    ) -> list[HieuSuatNhanVienPhanHoi]:
        """Thống kê số đơn COMPLETED và doanh thu theo từng nhân viên (giảm dần)."""
        dieu_kien_ngay = self._tao_dieu_kien_ngay(tu_ngay, den_ngay)

        so_don_col = func.count(DonHang.ma_dh).label("so_don_hoan_thanh")
        tong_doanh_thu_col = func.coalesce(func.sum(DonHang.thanh_tien), 0).label(
            "tong_doanh_thu"
        )

        dieu_kien_join = and_(
            DonHang.ma_nv == NhanVien.ma_nv,
            DonHang.trang_thai == "COMPLETED",
            *dieu_kien_ngay,
        )

        cau_lenh = (
            select(
                NhanVien.ma_nv,
                NhanVien.ho_ten,
                NhanVien.chuc_vu,
                NhanVien.dang_lam_viec,
                so_don_col,
                tong_doanh_thu_col,
            )
            .outerjoin(DonHang, dieu_kien_join)
            .group_by(
                NhanVien.ma_nv,
                NhanVien.ho_ten,
                NhanVien.chuc_vu,
                NhanVien.dang_lam_viec,
            )
            .order_by(
                tong_doanh_thu_col.desc(),
                so_don_col.desc(),
                NhanVien.ma_nv,
            )
        )

        if ma_nv is not None:
            cau_lenh = cau_lenh.where(NhanVien.ma_nv == ma_nv)

        ds_ket_qua: list[HieuSuatNhanVienPhanHoi] = []
        for dong in self._db.execute(cau_lenh):
            so_don = int(dong.so_don_hoan_thanh)
            doanh_thu = int(round(dong.tong_doanh_thu))
            ds_ket_qua.append(
                HieuSuatNhanVienPhanHoi(
                    ma_nv=dong.ma_nv,
                    ho_ten=dong.ho_ten,
                    chuc_vu=dong.chuc_vu,
                    dang_lam_viec=bool(dong.dang_lam_viec),
                    so_don_hoan_thanh=so_don,
                    tong_doanh_thu=doanh_thu,
                    gia_tri_trung_binh_don=round(doanh_thu / so_don) if so_don > 0 else 0,
                )
            )
        return ds_ket_qua

    def thong_ke_top_san_pham(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        sap_xep_theo: Literal["doanh_thu", "so_luong"] = "doanh_thu",
        gioi_han: int = 10,
    ) -> list[SanPhamBanChayPhanHoi]:
        """Lấy danh sách sản phẩm bán chạy nhất theo doanh thu hoặc số lượng."""
        dieu_kien_ngay = self._tao_dieu_kien_ngay(tu_ngay, den_ngay)

        tong_so_luong_col = func.coalesce(func.sum(ChiTietDonHang.so_luong), 0).label(
            "tong_so_luong_ban"
        )
        tong_doanh_thu_col = func.coalesce(
            func.sum(ChiTietDonHang.so_luong * ChiTietDonHang.don_gia), 0
        ).label("tong_doanh_thu")

        thu_tu_sap_xep = (
            (tong_so_luong_col.desc(), tong_doanh_thu_col.desc(), SanPham.ma_sp)
            if sap_xep_theo == "so_luong"
            else (tong_doanh_thu_col.desc(), tong_so_luong_col.desc(), SanPham.ma_sp)
        )

        cau_lenh = (
            select(
                SanPham.ma_sp,
                SanPham.ten_sp,
                SanPham.ma_loai_sp,
                LoaiSP.ten_loai_sp,
                tong_so_luong_col,
                tong_doanh_thu_col,
                SanPham.ton_kho,
            )
            .select_from(ChiTietDonHang)
            .join(DonHang, DonHang.ma_dh == ChiTietDonHang.ma_dh)
            .join(SanPham, SanPham.ma_sp == ChiTietDonHang.ma_sp)
            .join(LoaiSP, LoaiSP.ma_loai_sp == SanPham.ma_loai_sp)
            .where(DonHang.trang_thai == "COMPLETED", *dieu_kien_ngay)
            .group_by(
                SanPham.ma_sp,
                SanPham.ten_sp,
                SanPham.ma_loai_sp,
                LoaiSP.ten_loai_sp,
                SanPham.ton_kho,
            )
            .order_by(*thu_tu_sap_xep)
            .limit(gioi_han)
        )

        ds_ket_qua: list[SanPhamBanChayPhanHoi] = []
        for dong in self._db.execute(cau_lenh):
            ds_ket_qua.append(
                SanPhamBanChayPhanHoi(
                    ma_sp=dong.ma_sp,
                    ten_sp=dong.ten_sp,
                    ma_loai_sp=dong.ma_loai_sp,
                    ten_loai_sp=dong.ten_loai_sp,
                    tong_so_luong_ban=int(dong.tong_so_luong_ban),
                    tong_doanh_thu=int(round(dong.tong_doanh_thu)),
                    ton_kho_hien_tai=int(dong.ton_kho),
                )
            )
        return ds_ket_qua

    def thong_ke_theo_loai_sp(
        self,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
    ) -> list[DoanhThuLoaiSPPhanHoi]:
        """Thống kê số đơn hàng, sản lượng bán và doanh thu theo từng loại sản phẩm."""
        dieu_kien_ngay = self._tao_dieu_kien_ngay(tu_ngay, den_ngay)

        so_don_col = func.count(func.distinct(DonHang.ma_dh)).label("so_don_hang")
        tong_so_luong_col = func.coalesce(func.sum(ChiTietDonHang.so_luong), 0).label(
            "tong_so_luong_ban"
        )
        tong_doanh_thu_col = func.coalesce(
            func.sum(ChiTietDonHang.so_luong * ChiTietDonHang.don_gia), 0
        ).label("tong_doanh_thu")

        cau_lenh = (
            select(
                LoaiSP.ma_loai_sp,
                LoaiSP.ten_loai_sp,
                so_don_col,
                tong_so_luong_col,
                tong_doanh_thu_col,
            )
            .select_from(ChiTietDonHang)
            .join(DonHang, DonHang.ma_dh == ChiTietDonHang.ma_dh)
            .join(SanPham, SanPham.ma_sp == ChiTietDonHang.ma_sp)
            .join(LoaiSP, LoaiSP.ma_loai_sp == SanPham.ma_loai_sp)
            .where(DonHang.trang_thai == "COMPLETED", *dieu_kien_ngay)
            .group_by(LoaiSP.ma_loai_sp, LoaiSP.ten_loai_sp)
            .order_by(
                tong_doanh_thu_col.desc(),
                tong_so_luong_col.desc(),
                LoaiSP.ma_loai_sp,
            )
        )

        ds_ket_qua: list[DoanhThuLoaiSPPhanHoi] = []
        for dong in self._db.execute(cau_lenh):
            ds_ket_qua.append(
                DoanhThuLoaiSPPhanHoi(
                    ma_loai_sp=dong.ma_loai_sp,
                    ten_loai_sp=dong.ten_loai_sp,
                    so_don_hang=int(dong.so_don_hang),
                    tong_so_luong_ban=int(dong.tong_so_luong_ban),
                    tong_doanh_thu=int(round(dong.tong_doanh_thu)),
                )
            )
        return ds_ket_qua