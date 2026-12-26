# Hướng dẫn Khởi tạo & Import Dataset Superstore

Hệ thống vận hành thống nhất trên **1 ứng dụng FastAPI (cổng `8000`)** và **1 database PostgreSQL Local**, cho phép Quản trị viên đăng nhập và nạp trọn vẹn `data/Dataset_Superstore.xlsx` trực tiếp trên website **Mây POS** hoặc qua RESTful API / Postman.

---

## 1. Cấu hình kết nối (`.env`)

Sao chép `.env.example` thành `.env`:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:5432/sales_management_superstore
JWT_SECRET_KEY=<chuoi-bi-mat-toi-thieu-32-ky-tu>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
APP_TIMEZONE=Asia/Ho_Chi_Minh
SUPERSTORE_DATABASE_NAME=sales_management_superstore
```

---

## 2. Khởi tạo Database PostgreSQL Local và Admin tối thiểu

1. Tạo database UTF-8 trên PostgreSQL Local (chỉ thực hiện lần đầu):
   ```bash
   docker exec ie221-postgres psql -U <user> -d postgres -c \
     "CREATE DATABASE sales_management_superstore WITH ENCODING 'UTF8' LC_COLLATE 'en_US.utf8' LC_CTYPE 'en_US.utf8' TEMPLATE template0;"
   ```
2. Khởi tạo đủ **10 bảng** và **duy nhất 1 tài khoản Admin tối thiểu** (`NV001` / `TK001` / `admin_01` / `Admin@123`):
   ```bash
   .venv/bin/python -m scripts.init_superstore_db
   ```
   - An toàn khi chạy lặp (**idempotent**), không xóa hay ghi đè dữ liệu hiện có.
   - Không tạo dữ liệu nghiệp vụ giả trước khi Import.
   - `NV001` và `TK001` trùng khớp với tài khoản quản trị trong `Dataset_Superstore.xlsx` nên không phát sinh xung đột khi Confirm.

3. Khởi động máy chủ duy nhất tại cổng `8000`:
   ```bash
   ./scripts/run.sh
   # hoặc trên macOS / Linux / Windows:
   .venv/bin/python -m scripts.run
   ```

---

## 3. Quy trình Import Dataset Superstore trên Website Mây POS

1. Mở http://127.0.0.1:8000/ và đăng nhập Admin: **`admin_01` / `Admin@123`**.
2. Chọn mục **Import Superstore** trên thanh điều hướng trái (chỉ hiển thị với Admin; Staff không truy cập được).
3. Chọn tệp `data/Dataset_Superstore.xlsx` và bấm **Xem trước dữ liệu**:
   - Kiểm tra 6 sheet bắt buộc: `Orders`, `LoaiSP`, `NhanVien`, `SanPham`, `KhachHang`, `DonHang`.
   - Kiểm tra cột bắt buộc, kiểu dữ liệu, trùng lặp, khóa ngoại và quy đổi `1 USD = 26.000 VNĐ`.
   - Hiển thị thống kê dự kiến (**chưa ghi vào database**):
     - **13** nhân viên, **12** tài khoản, **793** khách hàng, **17** loại sản phẩm, **3** nhà cung cấp, **1.862** sản phẩm, **5.009** đơn hàng, **9.986** chi tiết đơn hàng, **1.862** bản ghi tồn đầu `TON_DAU`.
     - Tổng tồn kho: **487.913** · Tổng doanh thu: **59.727.222.326 VNĐ** · Khoảng ngày: **04/01/2011 → 31/12/2014**.
     - 0 lỗi, 1 cảnh báo gộp 8 dòng trùng `(Order ID, Product ID)`.
     - Dữ liệu mẫu 5 dòng đầu cho Sản phẩm, Khách hàng, Đơn hàng.
4. Bấm **Xác nhận nhập dữ liệu**:
   - Toàn bộ 8 bảng nghiệp vụ + **1.862** bản ghi `TON_DAU` (`nguon_ton_dau = 'HE_THONG'`) được ghi trong **1 transaction** duy nhất; nếu có lỗi sẽ rollback toàn bộ.
   - Không tạo `BAN_HANG` cho 5.009 đơn lịch sử 2011–2014 (đơn lịch sử bị chặn hủy `409` để tránh cộng khống tồn kho).
5. Sau khi hoàn tất, chuyển sang **Tổng quan**, **Sản phẩm**, **Đơn hàng**, **Quản lý kho** hoặc xem lại lô đã nhập trong bảng **Lịch sử Import Superstore**.

---

## 4. Các cơ chế bảo vệ và xử lý lỗi thường gặp

- **Chỉ cho phép trên PostgreSQL Local:** Chặn `403` nếu phát hiện máy chủ remote/Neon hoặc `current_database()` khác `SUPERSTORE_DATABASE_NAME`.
- **Chặn nhập trùng (`409`):** Nếu database đã có dữ liệu nghiệp vụ hoặc đã có lô `SUPERSTORE` ở trạng thái `CONFIRMED`, cả Preview và Confirm đều bị từ chối và giao diện khóa nút xác nhận.
- **Chống xung đột đồng thời (`SELECT ... FOR UPDATE`):** Khóa dòng `nhan_vien (NV001)` và `lo_import` để 2 request Confirm đồng thời chỉ cho phép đúng 1 thành công (`200`) và 1 bị chặn (`409`); Preview đồng thời không ghi đè lô đã `CONFIRMED` và không xóa file staging của phiên đang xác nhận.
- **Sai định dạng / thiếu sheet / dữ liệu lỗi:** Trả `400` (không phải `.xlsx` hoặc file hỏng) hoặc `422` (kèm danh sách lỗi chi tiết theo Sheet/Dòng/Cột/Nguyên nhân), giữ nguyên database không thay đổi.
