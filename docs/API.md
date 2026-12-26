# Tài liệu API – Hệ thống Quản lý Bán hàng và Tồn kho (IE221)

Tài liệu mô tả đầy đủ **55 RESTful API endpoint** thuộc **12 nhóm chức năng** thực tế được đăng ký trong FastAPI (`app/main.py`). Truy cập Swagger UI tương tác tại `http://127.0.0.1:8000/docs`.

---

## 1. Quy ước chung

- **Base URL:** `http://127.0.0.1:8000`
- **Xác thực:** JWT Bearer Token (`HS256`, lấy từ `POST /api/auth/login`).
  ```http
  Authorization: Bearer <access_token>
  ```
- **Thống kê theo HTTP Method:** **29 GET**, **13 POST**, **6 PUT**, **3 PATCH**, **4 DELETE** (tổng **55 API**).
- **Mã trạng thái HTTP phổ biến:**
  - `200 OK` / `201 Created`: thành công.
  - `400 Bad Request`: định dạng đầu vào/file `.xlsx` không hợp lệ hoặc vượt giới hạn.
  - `401 Unauthorized`: thiếu token, token hết hạn/sai, sai mật khẩu.
  - `403 Forbidden`: không đủ quyền (Staff gọi API chỉ dành cho Admin), tài khoản bị khóa hoặc kết nối không phải PostgreSQL Local hợp lệ.
  - `404 Not Found`: không tìm thấy mã bản ghi.
  - `409 Conflict`: trùng mã, khóa ngoại đang được sử dụng, không đủ tồn kho, hủy đơn 2 lần, hủy đơn lịch sử không có `BAN_HANG`, xác nhận lặp/sai phiên preview hoặc database đã có dữ liệu nghiệp vụ khi Import Superstore.
  - `422 Unprocessable Entity`: sai schema Pydantic, cố sửa tồn kho qua `PUT /api/products/{ma_sp}`, hoặc file `Dataset_Superstore.xlsx` thiếu sheet/thiếu cột/sai kiểu dữ liệu.

---

## 2. Danh sách chi tiết 55 Endpoint theo 12 nhóm

### 2.1. Kiểm tra hệ thống (1 endpoint)

| Method | Endpoint | Quyền | Mô tả |
|---|---|---|---|
| `GET` | `/api/health` | Công khai | Kiểm tra tình trạng API và kết nối PostgreSQL (`{"status": "ok", "database": "connected", "result": 1}`). |

### 2.2. Xác thực – Auth (3 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `POST` | `/api/auth/login` | Công khai | Body JSON: `ten_dang_nhap`, `mat_khau` -> trả về `access_token`, `token_type`, `tai_khoan`. |
| `GET` | `/api/auth/me` | Admin & Staff | Trả về thông tin tài khoản hiện tại từ JWT. |
| `POST` | `/api/auth/register` | Chỉ Admin | Body JSON: `ma_tk`, `ten_dang_nhap`, `mat_khau`, `vai_tro`, `ma_nv` -> `201 Created`. |

### 2.3. Quản lý Tài khoản – Accounts (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/accounts` | Chỉ Admin | Query: `vai_tro`, `dang_hoat_dong`, `tu_khoa`, `bo_qua`, `gioi_han`. |
| `GET` | `/api/accounts/{ma_tk}` | Chỉ Admin | Path: `ma_tk`. |
| `PATCH` | `/api/accounts/{ma_tk}/role` | Chỉ Admin | Body JSON: `vai_tro` (`ADMIN` / `STAFF`). |
| `PATCH` | `/api/accounts/{ma_tk}/status` | Chỉ Admin | Body JSON: `dang_hoat_dong` (`true` / `false`). |
| `PATCH` | `/api/accounts/{ma_tk}/reset-password` | Chỉ Admin | Body JSON: `mat_khau_moi`. |

### 2.4. Quản lý Nhân viên – Employees (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/employees` | Chỉ Admin | Query: `tu_khoa`, `dang_lam_viec`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/employees` | Chỉ Admin | Body JSON: `ma_nv`, `ho_ten`, `email`, `sdt`, `chuc_vu`, `luong_cb` -> `201`. |
| `GET` | `/api/employees/{ma_nv}` | Chỉ Admin | Path: `ma_nv`. |
| `PUT` | `/api/employees/{ma_nv}` | Chỉ Admin | Body JSON: cập nhật một phần thông tin nhân viên. |
| `DELETE` | `/api/employees/{ma_nv}` | Chỉ Admin | Xóa mềm (`dang_lam_viec = false`), bảo toàn lịch sử đơn hàng. |

### 2.5. Quản lý Khách hàng – Customers (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/customers` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/customers` | Admin & Staff | Body JSON: `ma_kh`, `ho_ten`, `sdt`, `email`, `dia_chi` -> `201`. |
| `GET` | `/api/customers/{ma_kh}` | Admin & Staff | Path: `ma_kh`. |
| `PUT` | `/api/customers/{ma_kh}` | Admin & Staff | Body JSON: cập nhật một phần thông tin khách hàng. |
| `DELETE` | `/api/customers/{ma_kh}` | Chỉ Admin | Xóa khách hàng chưa phát sinh đơn hàng (`409` nếu đã có đơn). |

### 2.6. Quản lý Loại sản phẩm – Categories (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/categories` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/categories` | Chỉ Admin | Body JSON: `ma_loai_sp`, `ten_loai_sp`, `mo_ta` -> `201`. |
| `GET` | `/api/categories/{ma_loai_sp}` | Admin & Staff | Path: `ma_loai_sp`. |
| `PUT` | `/api/categories/{ma_loai_sp}` | Chỉ Admin | Body JSON: `ten_loai_sp`, `mo_ta`. |
| `DELETE` | `/api/categories/{ma_loai_sp}` | Chỉ Admin | `200 OK` nếu chưa có sản phẩm; `409` nếu đang được sử dụng. |

### 2.7. Quản lý Nhà cung cấp – Suppliers (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/suppliers` | Admin & Staff | Query: `tu_khoa`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/suppliers` | Chỉ Admin | Body JSON: `ma_ncc`, `ten_ncc`, `email`, `sdt`, `dia_chi`, `dang_hop_tac` -> `201`. |
| `GET` | `/api/suppliers/{ma_ncc}` | Admin & Staff | Path: `ma_ncc`. |
| `PUT` | `/api/suppliers/{ma_ncc}` | Chỉ Admin | Body JSON: cập nhật một phần thông tin nhà cung cấp. |
| `DELETE` | `/api/suppliers/{ma_ncc}` | Chỉ Admin | `200 OK` nếu chưa có sản phẩm; `409` nếu đang được sử dụng. |

### 2.8. Quản lý Sản phẩm & Nhập kho thủ công – Products (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/products` | Admin & Staff | Query: `tu_khoa`, `ma_loai_sp`, `dang_kinh_doanh`, `bo_qua`, `gioi_han`. |
| `POST` | `/api/products` | Chỉ Admin | Body JSON: `ma_sp`, `ten_sp`, `ma_loai_sp`, `ma_ncc`, `don_gia`, `ton_kho`, `dang_kinh_doanh` -> `201` (tự ghi `TON_DAU`). |
| `GET` | `/api/products/{ma_sp}` | Admin & Staff | Path: `ma_sp`. |
| `PUT` | `/api/products/{ma_sp}` | Chỉ Admin | Body JSON: `ten_sp`, `ma_loai_sp`, `ma_ncc`, `don_gia`, `dang_kinh_doanh` (từ chối `422` nếu truyền `ton_kho`). |
| `POST` | `/api/products/{ma_sp}/restock` | Chỉ Admin | Body JSON: `so_luong` (> 0), `ghi_chu` -> nhập kho thủ công, cộng tồn và ghi `NHAP_THU_CONG`. |

### 2.9. Nhật ký biến động tồn kho – Inventory Ledger (5 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `POST` | `/api/inventory/init-opening-stock` | Chỉ Admin | Body JSON tùy chọn (`ghi_chu`) -> ghi `TON_DAU` idempotent cho sản phẩm chưa có lịch sử. |
| `POST` | `/api/inventory/adjustments` | Chỉ Admin | Body JSON: `ma_sp`, `so_luong_dieu_chinh` hoặc `ton_thuc_te`, `ly_do` -> `201` (`DIEU_CHINH`). |
| `GET` | `/api/inventory/history` | Chỉ Admin | Query: `ma_sp`, `loai_giao_dich`, `ma_nv`, `ma_dh`, `ma_lo`, `tu_ngay`, `den_ngay`, `sap_xep`, `bo_qua`, `gioi_han`. |
| `GET` | `/api/inventory/history/{ma_lich_su}` | Chỉ Admin | Path: `ma_lich_su` (bất biến, không hỗ trợ sửa/xóa). |
| `GET` | `/api/inventory/products/{ma_sp}/card` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `loai_giao_dich`, `bo_qua`, `gioi_han` -> thẻ kho chi tiết sản phẩm. |

### 2.10. Quản lý Đơn hàng – Orders (4 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `GET` | `/api/orders` | Admin & Staff | Query: `bo_qua`, `gioi_han` (Admin xem mọi đơn; Staff chỉ xem đơn của mình). |
| `POST` | `/api/orders` | Admin & Staff | Body JSON: `ma_dh` (tùy chọn), `ma_kh` (nullable cho Khách lẻ), `chi_tiet` (`[{"ma_sp", "so_luong"}]`) -> `201`, khóa dòng sản phẩm, trừ tồn và ghi `BAN_HANG`. |
| `GET` | `/api/orders/{ma_dh}` | Admin & Staff | Path: `ma_dh` (Staff không xem được đơn của Staff khác -> `403`). |
| `PUT` | `/api/orders/{ma_dh}/cancel` | Chỉ Admin | Hủy đơn `COMPLETED` có đủ `BAN_HANG`, hoàn kho và ghi `HOAN_HUY_DON`; `409` nếu đã hủy hoặc là đơn lịch sử Superstore không có `BAN_HANG`. |

### 2.11. Import Dataset Superstore – Batch Imports (4 endpoints)

| Method | Endpoint | Quyền | Tham số / Body chính |
|---|---|---|---|
| `POST` | `/api/imports/superstore/preview` | Chỉ Admin | `multipart/form-data`: `file` (`Dataset_Superstore.xlsx`), `ma_lo` (tùy chọn). Kiểm tra 6 sheet chuẩn, cột bắt buộc, dữ liệu, FK, quy đổi `1 USD = 26.000 VNĐ`, trả thống kê & dữ liệu mẫu; chưa ghi dữ liệu nghiệp vụ (`409` nếu DB đã có dữ liệu). |
| `POST` | `/api/imports/superstore/{ma_lo}/confirm` | Chỉ Admin | Body JSON: `ma_bam_file`, `ma_phien_preview`. Khóa dòng `NV001` & `lo_import`, nạp toàn bộ 8 bảng nghiệp vụ + khởi tạo `TON_DAU` (`HE_THONG`) trong 1 transaction; rollback toàn bộ nếu lỗi (`409` nếu xác nhận lặp hoặc DB xung đột). |
| `GET` | `/api/imports` | Chỉ Admin | Query: `trang_thai`, `bo_qua`, `gioi_han` -> liệt kê lịch sử các lô Import Dataset Superstore. |
| `GET` | `/api/imports/{ma_lo}` | Chỉ Admin | Xem chi tiết một lô Import Superstore gồm trạng thái, thống kê, lỗi (nếu có) và nhật ký tồn đầu liên quan. |

### 2.12. Báo cáo & Thống kê + Xuất Excel – Reports (8 endpoints)

| Method | Endpoint | Quyền | Tham số chính & Kết quả |
|---|---|---|---|
| `GET` | `/api/reports/low-stock` | Chỉ Admin | Query: `nguong` (>= 0), `bo_qua`, `gioi_han` -> sản phẩm có tồn hiện tại `<= nguong`. |
| `GET` | `/api/reports/revenue` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `nhom_theo` (`day`/`month`/`year`). Chỉ tính đơn `COMPLETED`. |
| `GET` | `/api/reports/top-products` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `sap_xep_theo` (`doanh_thu`/`so_luong`), `gioi_han`. |
| `GET` | `/api/reports/employees` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`. |
| `GET` | `/api/reports/categories` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`. |
| `GET` | `/api/reports/inventory` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `ma_sp`, `nguong_ton_thap`. Công thức: `Tồn cuối = Tồn đầu + Nhập - Xuất bán + Hoàn hủy + Điều chỉnh`. |
| `GET` | `/api/reports/export/business` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `gioi_han_top_sp` -> tải `.xlsx` gồm 4 sheet: *Tổng quan*, *Doanh thu theo ngày*, *Sản phẩm bán chạy*, *Hiệu suất nhân viên*. |
| `GET` | `/api/reports/export/inventory` | Chỉ Admin | Query: `tu_ngay`, `den_ngay`, `ma_sp`, `nguong_ton_thap` -> tải `.xlsx` gồm 3 sheet: *Xuất nhập tồn*, *Nhật ký kho chi tiết*, *Hàng dưới ngưỡng tồn kho*. |
