"""Package chứa các lớp Model ánh xạ bảng trong cơ sở dữ liệu PostgreSQL."""

from app.models.khach_hang import KhachHang
from app.models.nhan_vien import NhanVien
from app.models.tai_khoan import TaiKhoan
from app.models.loai_sp import LoaiSP
from app.models.nha_cung_cap import NhaCungCap
from app.models.san_pham import SanPham
from app.models.don_hang import DonHang
from app.models.ctdh import ChiTietDonHang

__all__ = ["NhanVien", "TaiKhoan", "KhachHang", "LoaiSP", "NhaCungCap", "SanPham", "DonHang", "ChiTietDonHang",]