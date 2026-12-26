# Tài liệu API – Hệ thống Quản lý Bán hàng và Tồn kho (IE221)

Tài liệu mô tả đầy đủ **59 endpoint** thực tế được đăng ký trong FastAPI (`app/main.py`), bao gồm 57 endpoint gốc và 2 endpoint Import Dataset Superstore. Để xem chi tiết từng trường schema và thử nghiệm trực tiếp, truy cập Swagger UI tại `http://127.0.0.1:8000/docs` (Demo) hoặc `http://127.0.0.1:8001/docs` (Superstore).

---

## 1. Quy ước chung

- **Base URL cục bộ:** `http://127.0.0.1:8000`
- **Xác thực:** JWT Bearer Token (thuật toán `HS256`, lấy từ `POST /api/auth/login`).
- **Header xác thực:**
  ```http
  Authorization: Bearer <access_token>
  ```
- **Vai trò phân quyền:**
  - `Công khai`: không cần token (`/api/health`, `/api/auth/login`).
  - `Admin & Staff`: mọi tài khoản đang hoạt động (`dang_hoat_dong = true`).
  - `Chỉ Admin`: tài khoản có `vai_tro = "ADMIN"`.
- **Mã trạng thái HTTP phổ biến:**
  - `200 OK` / `201 Created` / `204 No Content`: thành công.
  - `400 Bad Request`: dữ liệu đầu vào không hợp lệ theo quy tắc nghiệp vụ (ví dụ `tu_ngay > den_ngay`, file sai định dạng `.xlsx`).
  - `401 Unauthorized`: thiếu token, token hết hạn/sai, sai mật khẩu.
  - `403 Forbidden`: không đủ quyền truy cập (ví dụ Staff gọi API chỉ dành cho Admin) hoặc tài khoản bị khóa.
  - `404 Not Found`: không tìm thấy mã đối tượng.
  - `409 Conflict`: xung đột dữ liệu/nghiệp vụ (trùng mã, xóa bản ghi đang có khóa ngoại, không đủ tồn kho, hủy đơn 2 lần, hủy đơn lịch sử không có `BAN_HANG`, xác nhận nhầm phiên preview, thiếu lịch sử kho để lập báo cáo).
  - `422 Unprocessable Entity`: dữ liệu không khớp schema Pydantic, sửa tồn kho trực tiếp qua `PUT /api/products/{ma_sp}`, hoặc file Excel sai cột/sai kiểu/chứa công thức ngoài header.

---

## 2. Danh sách chi tiết 59 Endpoint theo nhóm

### 2.1. Kiểm tra hệ thống (1 endpoint)

| Method | Endpoint | Quyền | Mô tả |
|---|---|---|---|
| `GET` | `/api/health` | Công khai | Kiểm tra tình trạng hoạt động của API, kết nối PostgreSQL và môi trường hiện tại (`environment`, `superstore_import_enabled`, `peer_urls`). |

### 2.2. Xác thực – Authentication (3 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `POST` | `/api/auth/login` | Công khai | Body JSON: `ten_dang_nhap`, `mat_khau` -> trả về `access_token`, `token_type`, thông tin tài khoản. |
| `GET` | `/api/auth/me` | Admin & Staff | Trả về thông tin tài khoản đang đăng nhập từ JWT. |
| `POST` | `/api/auth/register` | Chỉ Admin | Body JSON: `ma_tk`, `ten_dang_nhap`, `mat_khau`, `vai_tro`, `ma_nv` -> `201 Created`. |

Ví dụ đăng nhập:
```json
// Request: POST /api/auth/login
{ "ten_dang_nhap": "admin_01", "mat_khau": "Admin@123" }

// Response 200:
{
  "access_token": "<jwt_token>",
  "token_type": "bearer",
  "tai_khoan": { "ma_tk": "TK001", "ten_dang_nhap": "admin_01", "vai_tro": "ADMIN", "ma_nv": "NV001" }
}
```

### 2.3. Quản lý tài khoản – Accounts (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/accounts` | Chỉ Admin | Query: `vai_tro`, `dang_hoat_dong`, `tu_khoa`, `bo_qua`, `gioi_han`. |
| `GET` | `/api/accounts/{ma_tk}` | Chỉ Admin | Path: `ma_tk`. |
| `PATCH` | `/api/accounts/{ma_tk}/role` | Chỉ Admin | Body JSON: `vai_tro` (`ADMIN` hoặc `STAFF`). |
| `PATCH` | `/api/accounts/{ma_tk}/status` | Chỉ Admin | Body JSON: `dang_hoat_dong` (`true`/`false`). |
| `PATCH` | `/api/accounts/{ma_tk}/reset-password` | Chỉ Admin | Body JSON: `mat_khau_moi`. |

### 2.4. Quản lý nhân viên – Employees (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/employees` | Chỉ Admin | Query: `tu_khoa`, `dang_lam_viec`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/employees` | Chỉ Admin | Body JSON: `ma_nv`, `ho_ten`, `email`, `sdt`, `chuc_vu`, `luong_cb` -> `201`. |
| `GET` | `/api/employees/{ma_nv}` | Chỉ Admin | Path: `ma_nv`. |
| `PUT` | `/api/employees/{ma_nv}` | Chỉ Admin | Body JSON: cập nhật một phần thông tin nhân viên. |
| `DELETE` | `/api/employees/{ma_nv}` | Chỉ Admin | Xóa mềm (`dang_lam_viec = false`), giữ toàn vẹn lịch sử đơn hàng. |

### 2.5. Quản lý khách hàng – Customers (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/customers` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/customers` | Admin & Staff | Body JSON: `ma_kh`, `ho_ten`, `sdt`, `email`, `dia_chi` -> `201`. |
| `GET` | `/api/customers/{ma_kh}` | Admin & Staff | Path: `ma_kh`. |
| `PUT` | `/api/customers/{ma_kh}` | Admin & Staff | Body JSON: cập nhật một phần thông tin khách hàng. |
| `DELETE` | `/api/customers/{ma_kh}` | Chỉ Admin | Xóa khách hàng chưa phát sinh đơn hàng (`409` nếu đã có đơn). |

### 2.6. Quản lý loại sản phẩm – Categories (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/categories` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/categories` | Chỉ Admin | Body JSON: `ma_loai_sp`, `ten_loai_sp`, `mo_ta` -> `201`. |
| `GET` | `/api/categories/{ma_loai_sp}` | Admin & Staff | Path: `ma_loai_sp`. |
| `PUT` | `/api/categories/{ma_loai_sp}` | Chỉ Admin | Body JSON: `ten_loai_sp`, `mo_ta` (cấm sửa mã hoặc gửi body trống). |
| `DELETE` | `/api/categories/{ma_loai_sp}` | Chỉ Admin | `200 OK` nếu chưa có sản phẩm; `409` nếu đang được sử dụng. |

### 2.7. Quản lý nhà cung cấp – Suppliers (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/suppliers` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/suppliers` | Chỉ Admin | Body JSON: `ma_ncc`, `ten_ncc`, `email`, `sdt`, `dia_chi`, `dang_hop_tac` -> `201`. |
| `GET` | `/api/suppliers/{ma_ncc}` | Admin & Staff | Path: `ma_ncc`. |
| `PUT` | `/api/suppliers/{ma_ncc}` | Chỉ Admin | Body JSON: cập nhật một phần thông tin nhà cung cấp. |
| `DELETE` | `/api/suppliers/{ma_ncc}` | Chỉ Admin | `200 OK` nếu chưa có sản phẩm; `409` nếu đang được sử dụng. |

### 2.8. Quản lý sản phẩm – Products (4 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/products` | Admin & Staff | Query: `tu_khoa`, `ma_loai_sp`, `dang_kinh_doanh`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/products` | Chỉ Admin | Body JSON: `ma_sp`, `ten_sp`, `ma_loai_sp`, `ma_ncc`, `don_gia`, `ton_kho`, `dang_kinh_doanh` -> `201` (tự ghi `TON_DAU` với `nguon_ton_dau = TAO_MOI_SP`). |
| `GET` | `/api/products/{ma_sp}` | Admin & Staff | Path: `ma_sp`. |
| `PUT` | `/api/products/{ma_sp}` | Chỉ Admin | Body JSON: `ten_sp`, `ma_loai_sp`, `ma_ncc`, `don_gia`, `dang_kinh_doanh` (từ chối `422` nếu cố truyền `ton_kho`). |

### 2.9. Tồn kho & Nhật ký biến động kho – Inventory (7 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `POST` | `/api/products/{ma_sp}/restock` | Chỉ Admin | Body JSON: `so_luong` (> 0), `ghi_chu` -> cộng tồn và ghi `NHAP_THU_CONG`. |
| `GET` | `/api/reports/low-stock` | Chỉ Admin | Query: `nguong` (>= 0), `bo_qua`, `gioi_han` -> sản phẩm có tồn hiện tại `<= nguong`. |
| `POST` | `/api/inventory/init-opening-stock` | Chỉ Admin | Body JSON tùy chọn (`ghi_chu`) -> ghi `TON_DAU` idempotent cho sản phẩm chưa có lịch sử. |
| `POST` | `/api/inventory/adjustments` | Chỉ Admin | Body JSON: `ma_sp`, `so_luong_dieu_chinh` hoặc `ton_thuc_te`, `ly_do` -> `201` (`DIEU_CHINH`). |
| `GET` | `/api/inventory/history` | Chỉ Admin | Query: `ma_sp`, `loai_giao_dich`, `ma_nv`, `ma_dh`, `ma_lo`, `tu_ngay`, `den_ngay`, `sap_xep`, `bo_qua`, `gioi_han`. |
| `GET` | `/api/inventory/history/{ma_lich_su}` | Chỉ Admin | Path: `ma_lich_su` (bản ghi bất biến, không có API sửa/xóa). |
| `GET` | `/api/inventory/products/{ma_sp}/card` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `loai_giao_dich`, `bo_qua`, `gioi_han` -> trả về thẻ kho đầy đủ. |

### 2.10. Quản lý đơn hàng – Orders (4 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/orders` | Admin & Staff | Query: `bo_qua`, `gioi_han` (Admin thấy mọi đơn; Staff chỉ thấy đơn mình tạo). |
| `POST` | `/api/orders` | Admin & Staff | Body JSON: `ma_dh`, `ma_kh`, `chi_tiet` (`[{"ma_sp", "so_luong"}]`) -> `201`, khóa dòng sản phẩm, trừ tồn và ghi `BAN_HANG`. |
| `GET` | `/api/orders/{ma_dh}` | Admin & Staff | Path: `ma_dh` (Staff không xem được đơn của Staff khác -> `403`). |
| `PUT` | `/api/orders/{ma_dh}/cancel` | Chỉ Admin | Hủy đơn `COMPLETED` có đủ lịch sử `BAN_HANG`, hoàn kho và ghi `HOAN_HUY_DON`; `409` nếu đã hủy hoặc là đơn lịch sử không có `BAN_HANG`. |

### 2.11. Nhập dữ liệu từ Excel – Excel Import (8 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/imports/templates/{loai_mau}` | Chỉ Admin | Path `loai_mau`: `products` hoặc `restock` -> tải file `.xlsx` mẫu. |
| `POST` | `/api/imports/products/preview` | Chỉ Admin | `multipart/form-data`: `file` (`.xlsx`), `ma_lo` (tùy chọn). Không thay đổi dữ liệu sản phẩm; trả về `ma_lo`, `ma_bam_file`, `ma_phien_preview`, `du_lieu_xem_truoc`. |
| `POST` | `/api/imports/restock/preview` | Chỉ Admin | `multipart/form-data`: `file` (`.xlsx`), `ma_lo` (tùy chọn). Từ chối `422` nếu sai kiểu, sai cột, có dữ liệu hoặc công thức ở cột không tiêu đề. |
| `POST` | `/api/imports/superstore/preview` | Chỉ Admin (Superstore) | `multipart/form-data`: `file` (`Dataset_Superstore.xlsx`), `ma_lo` (tùy chọn). Kiểm tra đủ 6 sheet, cột, FK, quy đổi VNĐ (`1 USD = 26.000 VNĐ`), trả thống kê & dữ liệu mẫu; chưa ghi dữ liệu nghiệp vụ (`403` ở môi trường Demo, `409` nếu DB đã có dữ liệu). |
| `POST` | `/api/imports/superstore/{ma_lo}/confirm` | Chỉ Admin (Superstore) | Body JSON: `ma_bam_file`, `ma_phien_preview`. Nạp trọn vẹn 8 bảng nghiệp vụ + khởi tạo `TON_DAU` (`HE_THONG`) trong 1 transaction; rollback toàn bộ nếu lỗi (`409` nếu xác nhận trùng hoặc DB xung đột). |
| `POST` | `/api/imports/{ma_lo}/confirm` | Chỉ Admin | Body JSON bắt buộc: `ma_bam_file`, `ma_phien_preview`. Kiểm tra khớp phiên mới nhất và tồn kho chưa đổi (`409` nếu lệch/trùng xác nhận); lỗi 1 dòng rollback cả lô. |
| `GET` | `/api/imports` | Chỉ Admin | Query: `loai_import` (`TAO_SAN_PHAM`, `NHAP_THEM_HANG`, `SUPERSTORE`), `trang_thai`, `bo_qua`, `gioi_han`. |
| `GET` | `/api/imports/{ma_lo}` | Chỉ Admin | Xem chi tiết trạng thái (`PREVIEW`, `INVALID`, `CONFIRMED`), dữ liệu xem trước, lỗi và kết quả thực thi. |

### 2.12. Báo cáo JSON – Reports (5 endpoints)

| Method | Endpoint | Quyền | Tham số chính |
|---|---|---|---|
| `GET` | `/api/reports/revenue` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `nhom_theo` (`day`/`month`/`year`). Chỉ tính đơn `COMPLETED`. |
| `GET` | `/api/reports/top-products` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `sap_xep_theo` (`doanh_thu`/`so_luong`), `gioi_han`. |
| `GET` | `/api/reports/employees` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`. |
| `GET` | `/api/reports/categories` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`. |
| `GET` | `/api/reports/inventory` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `ma_sp` (phân tách bằng dấu phẩy), `nguong_ton_thap`. Công thức: `Tồn cuối = Tồn đầu + Nhập - Xuất bán + Hoàn hủy + Điều chỉnh`. |

### 2.13. Xuất báo cáo Excel – Excel Export (2 endpoints)

| Method | Endpoint | Quyền | Tham số chính & Kết quả |
|---|---|---|---|
| `GET` | `/api/reports/export/business` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `gioi_han_top_sp` -> tải `.xlsx` gồm 4 sheet: *Tổng quan*, *Doanh thu theo ngày*, *Sản phẩm bán chạy*, *Hiệu suất nhân viên*. |
| `GET` | `/api/reports/export/inventory` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `ma_sp`, `nguong_ton_thap` -> tải `.xlsx` gồm 3 sheet: *Xuất nhập tồn*, *Nhật ký kho chi tiết*, *Hàng dưới ngưỡng tồn kho* (tính theo tồn cuối kỳ). |
