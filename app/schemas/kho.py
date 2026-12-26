"""Định nghĩa schema Pydantic cho Nhật ký biến động tồn kho, Thẻ kho và Kiểm kê."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.lich_su_kho import LoaiGiaoDichKho, NguonTonDau
from app.schemas.san_pham import MaDinhDanh, TON_KHO_TOI_DA


class LichSuKhoPhanHoi(BaseModel):
    """Một bản ghi biến động tồn kho trong bảng lich_su_kho."""

    model_config = ConfigDict(from_attributes=True)

    ma_lich_su: int
    ma_sp: str
    ten_sp: str | None = None
    thoi_gian: datetime
    ma_nv: str | None
    ten_nv: str | None = None
    loai_giao_dich: LoaiGiaoDichKho
    nguon_ton_dau: NguonTonDau | None = None
    so_luong_thay_doi: int
    ton_truoc: int
    ton_sau: int
    ma_dh: str | None
    ma_lo: str | None
    ghi_chu: str | None


class TheKhoPhanHoi(BaseModel):
    """Thẻ kho tổng hợp biến động và số dư của một sản phẩm."""

    ma_sp: str
    ten_sp: str
    ton_hien_tai: int
    ton_dau_ky: int | None = None
    tong_nhap: int
    tong_xuat_ban: int
    tong_hoan_huy: int
    tong_dieu_chinh: int
    ton_cuoi_ky: int | None = None
    tong_so_giao_dich: int
    lich_su: list[LichSuKhoPhanHoi]


class DieuChinhKhoYeuCau(BaseModel):
    """Yêu cầu điều chỉnh tồn kho khi kiểm kê (nhập tồn thực tế hoặc số chênh lệch)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ma_sp: MaDinhDanh
    so_luong_dieu_chinh: int | None = Field(
        default=None, strict=True, ge=-TON_KHO_TOI_DA, le=TON_KHO_TOI_DA
    )
    ton_thuc_te: int | None = Field(
        default=None, strict=True, ge=0, le=TON_KHO_TOI_DA
    )
    ly_do: str = Field(min_length=3, max_length=255)

    @model_validator(mode="after")
    def kiem_tra_phuong_thuc_dieu_chinh(self) -> "DieuChinhKhoYeuCau":
        """Bắt buộc chọn đúng một trong hai: so_luong_dieu_chinh hoặc ton_thuc_te."""
        co_chenh_lech = self.so_luong_dieu_chinh is not None
        co_ton_thuc_te = self.ton_thuc_te is not None
        if co_chenh_lech == co_ton_thuc_te:
            raise ValueError(
                "Cần cung cấp đúng một trong hai trường: so_luong_dieu_chinh hoặc ton_thuc_te."
            )
        if co_chenh_lech and self.so_luong_dieu_chinh == 0:
            raise ValueError("Số lượng điều chỉnh phải khác 0.")
        return self


class DieuChinhKhoPhanHoi(BaseModel):
    """Kết quả sau khi điều chỉnh tồn kho kiểm kê thành công."""

    ma_sp: str
    ten_sp: str
    ton_truoc: int
    so_luong_thay_doi: int
    ton_sau: int
    giao_dich: LichSuKhoPhanHoi


class KhoiTaoTonDauYeuCau(BaseModel):
    """Tùy chọn ghi chú khi khởi tạo tồn đầu từ dữ liệu sản phẩm hiện có."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ghi_chu: str | None = Field(
        default="Ghi nhận tồn đầu từ số dư hiện tại của hệ thống",
        max_length=255,
    )


class KhoiTaoTonDauPhanHoi(BaseModel):
    """Thống kê kết quả khởi tạo tồn đầu (idempotent)."""

    so_san_pham_da_khoi_tao: int
    so_san_pham_bo_qua: int
    tong_san_pham: int
    thoi_diem_khoi_tao: datetime
    san_pham_thieu_ton_dau: list[str] = Field(default_factory=list)
    canh_bao: str | None = None
