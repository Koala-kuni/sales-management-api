"""Lớp dịch vụ xử lý nghiệp vụ quản lý nhân viên (kế thừa DichVuCoSo)."""

from typing import override

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.core.exceptions import KhongTimThayDuLieu, LoiNghiepVu, TrungDuLieu
from app.models.nhan_vien import NhanVien
from app.schemas.nhan_vien import NhanVienCapNhat, NhanVienPhanHoi, NhanVienTaoMoi
from app.services.base import DichVuCoSo


class DichVuNhanVien(DichVuCoSo):
    """Quản lý CRUD và trạng thái làm việc của nhân viên."""

    @staticmethod
    def chuyen_doi_phan_hoi(nhan_vien: NhanVien) -> NhanVienPhanHoi:
        """Chuyển đổi đối tượng ORM NhanVien sang JSON phản hồi."""
        return NhanVienPhanHoi(
            ma_nv=nhan_vien.ma_nv,
            ho_ten=nhan_vien.ho_ten,
            email=nhan_vien.email,
            sdt=nhan_vien.sdt,
            chuc_vu=nhan_vien.chuc_vu,
            luong_cb=nhan_vien.luong_cb,
            dang_lam_viec=nhan_vien.dang_lam_viec,
            da_co_tai_khoan=nhan_vien.tai_khoan is not None,
        )

    def _kiem_tra_trung_lien_he(
        self,
        email: str | None,
        sdt: str | None,
        bo_qua_ma_nv: str | None = None,
    ) -> None:
        """Kiểm tra trùng lặp email hoặc số điện thoại với các nhân viên khác."""
        if email:
            cau_lenh = select(NhanVien).where(NhanVien.email == email)
            if bo_qua_ma_nv is not None:
                cau_lenh = cau_lenh.where(NhanVien.ma_nv != bo_qua_ma_nv)
            if self._db.execute(cau_lenh).scalar_one_or_none() is not None:
                raise TrungDuLieu(f"Email '{email}' đã thuộc về một nhân viên khác.")

        if sdt:
            cau_lenh = select(NhanVien).where(NhanVien.sdt == sdt)
            if bo_qua_ma_nv is not None:
                cau_lenh = cau_lenh.where(NhanVien.ma_nv != bo_qua_ma_nv)
            if self._db.execute(cau_lenh).scalar_one_or_none() is not None:
                raise TrungDuLieu(f"Số điện thoại '{sdt}' đã thuộc về một nhân viên khác.")

    @override
    def lay_danh_sach(
        self,
        tu_khoa: str | None = None,
        dang_lam_viec: bool | None = None,
        bo_qua: int = 0,
        gioi_han: int = 50,
    ) -> list[NhanVienPhanHoi]:
        """Lấy danh sách nhân viên có hỗ trợ tìm kiếm theo từ khóa, lọc trạng thái và phân trang."""
        cau_lenh = select(NhanVien).options(joinedload(NhanVien.tai_khoan))

        if tu_khoa:
            mau = f"%{tu_khoa.strip()}%"
            cau_lenh = cau_lenh.where(
                or_(
                    NhanVien.ma_nv.ilike(mau),
                    NhanVien.ho_ten.ilike(mau),
                    NhanVien.email.ilike(mau),
                    NhanVien.sdt.ilike(mau),
                )
            )

        if dang_lam_viec is not None:
            cau_lenh = cau_lenh.where(NhanVien.dang_lam_viec == dang_lam_viec)

        cau_lenh = cau_lenh.order_by(NhanVien.ma_nv).offset(bo_qua).limit(gioi_han)
        ds_nv = self._db.execute(cau_lenh).scalars().all()
        return [self.chuyen_doi_phan_hoi(nv) for nv in ds_nv]

    @override
    def lay_theo_ma(self, ma: str) -> NhanVienPhanHoi:
        """Lấy thông tin chi tiết một nhân viên theo ma_nv."""
        cau_lenh = (
            select(NhanVien)
            .options(joinedload(NhanVien.tai_khoan))
            .where(NhanVien.ma_nv == ma)
        )
        nhan_vien = self._db.execute(cau_lenh).scalar_one_or_none()
        if nhan_vien is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhân viên có mã '{ma}'.")
        return self.chuyen_doi_phan_hoi(nhan_vien)

    def tao_moi(self, du_lieu: NhanVienTaoMoi) -> NhanVienPhanHoi:
        """Thêm mới nhân viên sau khi kiểm tra không trùng mã, email và SĐT."""
        if self._db.get(NhanVien, du_lieu.ma_nv) is not None:
            raise TrungDuLieu(f"Mã nhân viên '{du_lieu.ma_nv}' đã tồn tại.")

        self._kiem_tra_trung_lien_he(email=du_lieu.email, sdt=du_lieu.sdt)

        nhan_vien_moi = NhanVien(
            ma_nv=du_lieu.ma_nv,
            ho_ten=du_lieu.ho_ten.strip(),
            email=du_lieu.email,
            sdt=du_lieu.sdt,
            chuc_vu=du_lieu.chuc_vu.strip(),
            luong_cb=du_lieu.luong_cb,
            dang_lam_viec=True,
        )
        self._db.add(nhan_vien_moi)
        self._luu_thay_doi(nhan_vien_moi)
        return self.chuyen_doi_phan_hoi(nhan_vien_moi)

    def cap_nhat(
        self,
        ma_nv: str,
        du_lieu: NhanVienCapNhat,
        ma_nv_hien_tai: str,
    ) -> NhanVienPhanHoi:
        """Cập nhật thông tin nhân viên; nếu chuyển sang nghỉ việc thì tự động khóa tài khoản."""
        cau_lenh = (
            select(NhanVien)
            .options(joinedload(NhanVien.tai_khoan))
            .where(NhanVien.ma_nv == ma_nv)
        )
        nhan_vien = self._db.execute(cau_lenh).scalar_one_or_none()
        if nhan_vien is None:
            raise KhongTimThayDuLieu(f"Không tìm thấy nhân viên có mã '{ma_nv}'.")

        du_lieu_sua = du_lieu.model_dump(exclude_unset=True)

        if du_lieu_sua.get("dang_lam_viec") is False and ma_nv == ma_nv_hien_tai:
            raise LoiNghiepVu("Không thể tự chuyển trạng thái nghỉ việc cho chính mình.")

        self._kiem_tra_trung_lien_he(
            email=du_lieu_sua.get("email"),
            sdt=du_lieu_sua.get("sdt"),
            bo_qua_ma_nv=ma_nv,
        )

        for ten_cot, gia_tri in du_lieu_sua.items():
            if isinstance(gia_tri, str):
                gia_tri = gia_tri.strip()
            setattr(nhan_vien, ten_cot, gia_tri)

        # Đồng bộ: nếu nhân viên ngừng làm việc thì tự khóa luôn tài khoản gắn kèm
        if nhan_vien.dang_lam_viec is False and nhan_vien.tai_khoan is not None:
            nhan_vien.tai_khoan.dang_hoat_dong = False

        self._luu_thay_doi(nhan_vien)
        return self.chuyen_doi_phan_hoi(nhan_vien)

    def ngung_lam_viec(self, ma_nv: str, ma_nv_hien_tai: str) -> NhanVienPhanHoi:
        """Xóa mềm nhân viên (đánh dấu ngừng làm việc và khóa tài khoản để giữ lịch sử đơn hàng)."""
        return self.cap_nhat(
            ma_nv=ma_nv,
            du_lieu=NhanVienCapNhat(dang_lam_viec=False),
            ma_nv_hien_tai=ma_nv_hien_tai,
        )