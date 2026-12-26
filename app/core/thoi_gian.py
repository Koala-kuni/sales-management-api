"""Tiện ích dùng chung xử lý múi giờ nghiệp vụ (mặc định Asia/Ho_Chi_Minh) và kiểm tra khoảng ngày."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings
from app.core.exceptions import LoiNghiepVu


def lay_ten_mui_gio_nghiep_vu() -> str:
    """Trả về tên chuẩn IANA của múi giờ nghiệp vụ (mặc định Asia/Ho_Chi_Minh)."""
    return settings.APP_TIMEZONE or "Asia/Ho_Chi_Minh"


def lay_mui_gio_nghiep_vu() -> ZoneInfo:
    """Trả về đối tượng ZoneInfo cho múi giờ nghiệp vụ của ứng dụng."""
    ten = lay_ten_mui_gio_nghiep_vu()
    try:
        return ZoneInfo(ten)
    except ZoneInfoNotFoundError as loi:
        raise LoiNghiepVu(
            f"Cấu hình múi giờ APP_TIMEZONE='{ten}' không hợp lệ.",
            ma_loi_http=400,
        ) from loi


def chuan_hoa_utc(thoi_diem: datetime) -> datetime:
    """Đảm bảo mọi đối tượng datetime đều có múi giờ UTC (tương thích cả SQLite và PostgreSQL)."""
    if thoi_diem.tzinfo is None:
        return thoi_diem.replace(tzinfo=timezone.utc)
    return thoi_diem.astimezone(timezone.utc)


def chuyen_sang_gio_nghiep_vu(thoi_diem: datetime) -> datetime:
    """Chuyển timestamp UTC sang múi giờ nghiệp vụ (ví dụ Asia/Ho_Chi_Minh)."""
    return chuan_hoa_utc(thoi_diem).astimezone(lay_mui_gio_nghiep_vu())


def ngay_theo_gio_nghiep_vu(thoi_diem: datetime) -> date:
    """Lấy ngày nghiệp vụ (date) tương ứng với một timestamp theo múi giờ ứng dụng."""
    return chuyen_sang_gio_nghiep_vu(thoi_diem).date()


def kiem_tra_khoang_ngay(
    tu_ngay: date | None,
    den_ngay: date | None,
) -> tuple[datetime | None, datetime | None]:
    """Kiểm tra tu_ngay <= den_ngay và đổi ranh giới ngày nghiệp vụ sang cặp [bat_dau, ket_thuc) theo UTC.

    Xử lý an toàn cả hai mốc biên date.min (0001-01-01) và date.max (9999-12-31)
    khi chuyển đổi sang UTC mà không phát sinh OverflowError.
    """
    if tu_ngay is not None and den_ngay is not None and tu_ngay > den_ngay:
        raise LoiNghiepVu(
            "Ngày bắt đầu (tu_ngay) không được lớn hơn ngày kết thúc (den_ngay).",
            ma_loi_http=400,
        )

    mui_gio = lay_mui_gio_nghiep_vu()

    moc_bat_dau: datetime | None = None
    if tu_ngay is not None:
        dau_ngay_local = datetime(tu_ngay.year, tu_ngay.month, tu_ngay.day, 0, 0, 0, tzinfo=mui_gio)
        offset = dau_ngay_local.utcoffset() or timedelta(0)
        if tu_ngay == date.min and offset > timedelta(0):
            # 0001-01-01 00:00 tại múi giờ dương lùi về năm 0 khi đổi sang UTC -> kẹp về mốc nhỏ nhất của UTC
            moc_bat_dau = datetime(1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        else:
            moc_bat_dau = dau_ngay_local.astimezone(timezone.utc)

    moc_ket_thuc: datetime | None = None
    if den_ngay is not None:
        if den_ngay == date.max:
            cuoi_ngay_local = datetime(
                9999, 12, 31, 23, 59, 59, 999999, tzinfo=mui_gio
            )
            offset = cuoi_ngay_local.utcoffset() or timedelta(0)
            if offset > timedelta(0):
                # Cuối 9999-12-31 ở múi giờ dương (ví dụ +07:00) tương ứng 9999-12-31 17:00:00 UTC
                moc_ket_thuc = cuoi_ngay_local.astimezone(timezone.utc) + timedelta(
                    microseconds=1
                )
            else:
                # Cuối 9999-12-31 ở UTC hoặc múi giờ âm đã lớn hơn mọi timestamp hợp lệ -> không cần chặn trên
                moc_ket_thuc = None
        else:
            ngay_ke_tiep = den_ngay + timedelta(days=1)
            dau_ngay_ke_local = datetime(
                ngay_ke_tiep.year,
                ngay_ke_tiep.month,
                ngay_ke_tiep.day,
                0,
                0,
                0,
                tzinfo=mui_gio,
            )
            moc_ket_thuc = dau_ngay_ke_local.astimezone(timezone.utc)

    return moc_bat_dau, moc_ket_thuc
