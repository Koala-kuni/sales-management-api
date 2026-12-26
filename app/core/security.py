"""Module xử lý bảo mật: băm mật khẩu (Argon2) và tạo/xác minh JWT (PyJWT)."""

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.exceptions import LoiXacThuc

# Khởi tạo bộ băm khuyến nghị của pwdlib (mặc định sử dụng thuật toán Argon2)
_bo_bam_mat_khau = PasswordHash.recommended()


def bam_mat_khau(mat_khau_tho: str) -> str:
    """Băm mật khẩu dạng văn bản thuần sang chuỗi băm Argon2."""
    return _bo_bam_mat_khau.hash(mat_khau_tho)


def kiem_tra_mat_khau(mat_khau_tho: str, mat_khau_bam: str) -> bool:
    """Kiểm tra mật khẩu người dùng nhập có khớp với chuỗi băm Argon2 trong CSDL hay không."""
    return _bo_bam_mat_khau.verify(mat_khau_tho, mat_khau_bam)


def tao_access_token(du_lieu: dict[str, Any], thoi_han_phut: int | None = None) -> str:
    """Tạo JWT access token có thời hạn dựa trên dữ liệu payload truyền vào."""
    noi_dung = du_lieu.copy()
    so_phut = (
        thoi_han_phut
        if thoi_han_phut is not None
        else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    thoi_diem_het_han = datetime.now(timezone.utc) + timedelta(minutes=so_phut)
    noi_dung.update({"exp": thoi_diem_het_han, "env": settings.APP_ENV})

    return jwt.encode(
        noi_dung,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def giai_ma_access_token(token: str) -> dict[str, Any]:
    """Giải mã và xác minh chữ ký, thời hạn của JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        moi_truong_token = payload.get("env")
        if moi_truong_token is not None and moi_truong_token != settings.APP_ENV:
            raise LoiXacThuc("Token không thuộc môi trường hiện tại, vui lòng đăng nhập lại.")
        return payload
    except jwt.ExpiredSignatureError as loi:
        raise LoiXacThuc("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.") from loi
    except jwt.InvalidTokenError as loi:
        raise LoiXacThuc("Token xác thực không hợp lệ.") from loi