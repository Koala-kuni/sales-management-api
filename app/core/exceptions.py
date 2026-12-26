"""Module định nghĩa các ngoại lệ nghiệp vụ (Custom Exception) cho hệ thống."""


class LoiNghiepVu(Exception):
    """Lớp ngoại lệ cơ sở cho toàn bộ lỗi nghiệp vụ trong hệ thống."""

    def __init__(
        self,
        thong_bao: str,
        ma_loi_http: int = 400,
        du_lieu_bo_sung: dict[str, object] | None = None,
    ) -> None:
        super().__init__(thong_bao)
        self.thong_bao = thong_bao
        self.ma_loi_http = ma_loi_http
        self.du_lieu_bo_sung = du_lieu_bo_sung


class KhongTimThayDuLieu(LoiNghiepVu):
    """Ngoại lệ khi không tìm thấy bản ghi theo mã yêu cầu (HTTP 404)."""

    def __init__(self, thong_bao: str = "Không tìm thấy dữ liệu yêu cầu.") -> None:
        super().__init__(thong_bao=thong_bao, ma_loi_http=404)


class TrungDuLieu(LoiNghiepVu):
    """Ngoại lệ khi dữ liệu duy nhất bị trùng lặp như mã, tên đăng nhập, SĐT (HTTP 409)."""

    def __init__(self, thong_bao: str = "Dữ liệu đã tồn tại trong hệ thống.") -> None:
        super().__init__(thong_bao=thong_bao, ma_loi_http=409)


class LoiXacThuc(LoiNghiepVu):
    """Ngoại lệ khi sai thông tin đăng nhập, token không hợp lệ hoặc tài khoản bị khóa (HTTP 401)."""

    def __init__(self, thong_bao: str = "Xác thực không hợp lệ.") -> None:
        super().__init__(thong_bao=thong_bao, ma_loi_http=401)


class KhongCoQuyenTruyCap(LoiNghiepVu):
    """Ngoại lệ khi vai trò người dùng không đủ quyền thực hiện chức năng (HTTP 403)."""

    def __init__(self, thong_bao: str = "Bạn không có quyền thực hiện chức năng này.") -> None:
        super().__init__(thong_bao=thong_bao, ma_loi_http=403)