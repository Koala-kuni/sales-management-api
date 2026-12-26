# Hướng dẫn Kiến trúc 2 Database Local & Import Dataset Superstore (Phương án C)

Trong sheet `Orders`, giữ nguyên tiêu đề cột `Category`. Mỗi dòng có thể dùng tên tiếng Việt hoặc tiếng Anh. Các tên tương ứng cùng trỏ tới một nhà cung cấp.

| Tiếng Việt | English | Mã nhà cung cấp |
|---|---|---|
| Nội thất | Furniture | NCC001 |
| Văn phòng phẩm | Office Supplies | NCC002 |
| Công nghệ | Technology | NCC003 |

Tài liệu mô tả chi tiết kiến trúc chạy đồng thời hai môi trường **Demo** (cổng `8000`) và **Superstore** (cổng `8001`) dùng chung một source code Backend + Frontend Mây POS, kèm quy trình tải và xác nhận `data/Dataset_Superstore.xlsx` trực tiếp trên website.

---

## 1. Kiến trúc 2 Database PostgreSQL Local dùng chung Source Code

```text
                    SOURCE CODE CHUNG (Backend + Frontend Mây POS)
                                          |
                        -------------------------------------
                        |                                   |
               FastAPI Demo (8000)                FastAPI Superstore (8001)
                  APP_ENV=demo                       APP_ENV=superstore
                   File: .env                      File: .env.superstore
                        |                                   |
             PostgreSQL: sales_management_demo    PostgreSQL: sales_management_superstore
                        |                                   |
           - Kịch bản Postman 21 bước (tổng 41)  - Website dữ liệu lớn Superstore
           - 57 API hoạt động nguyên vẹn         - Import Dataset Superstore trực tiếp trên Web
           - Chặn Import Superstore (HTTP 403)   - 1.862 SP · 793 KH · 5.009 đơn · 9.986 CTDH
```

- Cả hai database cùng có đúng **10 bảng** chuẩn SQLAlchemy ORM (`tai_khoan`, `nhan_vien`, `khach_hang`, `loai_sp`, `nha_cung_cap`, `san_pham`, `don_hang`, `ctdh`, `lo_import`, `lich_su_kho`).
- Không tạo thêm bảng thứ 11; chức năng Import Superstore tái sử dụng bảng `lo_import` với `loai_import = 'SUPERSTORE'`.
- Hai môi trường dùng **hai `JWT_SECRET_KEY` độc lập** và mang claim `"env"` (`demo` / `superstore`) trong JWT nên token của môi trường này tuyệt đối không dùng được ở môi trường kia.

---

## 2. Cấu hình môi trường (`.env` & `.env.superstore`)

- `.env` — cấu hình môi trường **Demo** (`APP_ENV=demo`, trỏ `sales_management_demo`), giữ nguyên không thay đổi.
- `.env.superstore` — cấu hình môi trường **Superstore** (`APP_ENV=superstore`, trỏ `sales_management_superstore`, đã được thêm vào `.gitignore`).
- `.env.superstore.example` — file cấu hình mẫu chỉ chứa placeholder.

```env
APP_ENV=superstore
DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:5432/sales_management_superstore
SUPERSTORE_DATABASE_NAME=sales_management_superstore
JWT_SECRET_KEY=<chuoi-bi-mat-superstore-rieng-toi-thieu-32-ky-tu>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
APP_TIMEZONE=Asia/Ho_Chi_Minh
DEMO_URL=http://127.0.0.1:8000/
SUPERSTORE_URL=http://127.0.0.1:8001/
```

---

## 3. Khởi tạo Database Superstore độc lập (macOS / Linux)

1. Tạo database `sales_management_superstore` (UTF-8, cùng instance PostgreSQL local với `sales_management_demo`, ví dụ trong Docker `ie221-postgres`):
   ```bash
   docker exec ie221-postgres psql -U <user> -d postgres -c \
     "CREATE DATABASE sales_management_superstore WITH ENCODING 'UTF8' LC_COLLATE 'en_US.utf8' LC_CTYPE 'en_US.utf8' TEMPLATE template0;"
   ```
2. Khởi tạo cấu trúc 10 bảng và **duy nhất 1 tài khoản Admin tối thiểu** (`NV001` / `TK001` / `admin_01` / `Admin@123`, trùng khớp nhân viên quản trị của Superstore nên không xung đột khi import):
   ```bash
   .venv/bin/python -m scripts.init_superstore_db
   ```
   > Lệnh trên là **idempotent** và **không bao giờ xóa dữ liệu có sẵn**. Không tự động nạp sẵn toàn bộ dataset để người dùng tự trải nghiệm upload trực tiếp trên website.

---

## 4. Khởi chạy đồng thời 2 môi trường (2 Terminal riêng)

### Trên macOS / Linux

- **Terminal 1 – Môi trường Demo (cổng 8000):**
  ```bash
  ./scripts/run_demo.sh
  # hoặc:
  .venv/bin/python -m scripts.run_demo
  ```
- **Terminal 2 – Môi trường Superstore (cổng 8001):**
  ```bash
  ./scripts/run_superstore.sh
  # hoặc:
  .venv/bin/python -m scripts.run_superstore
  ```

### Trên Windows (PowerShell)

- **Terminal 1 – Demo (cổng 8000):**
  ```powershell
  .\.venv\Scripts\python.exe -m scripts.run_demo
  ```
- **Terminal 2 – Superstore (cổng 8001):**
  ```powershell
  .\.venv\Scripts\python.exe -m scripts.run_superstore
  ```

### Địa chỉ truy cập

- **Mây POS Demo:** `http://127.0.0.1:8000/` · Swagger: `http://127.0.0.1:8000/docs`
- **Mây POS Superstore:** `http://127.0.0.1:8001/` · Swagger: `http://127.0.0.1:8001/docs`

---

## 5. Hai API Import Dataset Superstore (Chỉ Admin & Môi trường Superstore)

| Method | Endpoint | Chức năng |
|---|---|---|
| `POST` | `/api/imports/superstore/preview` | Upload `Dataset_Superstore.xlsx`, kiểm tra đủ 6 sheet & cột bắt buộc, dữ liệu, FK, quy đổi VNĐ (`1 USD = 26.000 VNĐ`), trả thống kê & dữ liệu mẫu; chưa ghi dữ liệu nghiệp vụ. |
| `POST` | `/api/imports/superstore/{ma_lo}/confirm` | Kiểm tra `ma_bam_file`, `ma_phien_preview`, trạng thái database, nạp trọn vẹn 8 bảng nghiệp vụ + khởi tạo **1.862** bản ghi `TON_DAU` (`nguon_ton_dau = 'HE_THONG'`) trong 1 transaction; rollback toàn bộ nếu lỗi. |

### Cơ chế bảo vệ bắt buộc

1. Chỉ cho phép khi `APP_ENV=superstore` và kết nối đúng database `sales_management_superstore` local (trả `403` trên Demo hoặc Neon).
2. Chỉ tài khoản `ADMIN` mới có quyền truy cập (`STAFF` nhận `403`).
3. Từ chối `409` nếu database đã có dữ liệu nghiệp vụ hoặc đã nhập Superstore trước đó.
4. Khóa dòng trên `nhan_vien (NV001)` và `lo_import` bằng `SELECT ... FOR UPDATE` để ngăn xác nhận lặp hoặc xác nhận đồng thời.
5. **Đơn lịch sử Superstore (2011–2014):** giữ nguyên trạng thái `COMPLETED`, không sinh `BAN_HANG`, và bị chặn hủy với `409` để tránh cộng khống tồn kho.

---

## 6. Quy trình Demo Import Dataset Superstore trên Website

1. Mở `http://127.0.0.1:8001/` — kiểm tra badge màu xanh lá **`SUPERSTORE`** trên màn hình đăng nhập.
2. Đăng nhập bằng tài khoản Admin tối thiểu: **`admin_01` / `Admin@123`**.
3. Vào mục **Nhập Excel** -> chọn tab **`Import Dataset Superstore`**.
4. Chọn file `data/Dataset_Superstore.xlsx` -> bấm **`Xem trước dữ liệu`**.
5. Quan sát kết quả Preview (chưa ghi vào CSDL):
   - **13** nhân viên, **12** tài khoản, **793** khách hàng, **17** loại sản phẩm, **3** nhà cung cấp, **1.862** sản phẩm, **5.009** đơn hàng, **9.986** chi tiết đơn hàng, **1.862** bản ghi `TON_DAU`.
   - Tổng tồn kho: **487.913** · Tổng doanh thu: **59.727.222.326 VNĐ** · Khoảng thời gian: **04/01/2011 → 31/12/2014**.
   - 0 lỗi, 1 cảnh báo gộp 8 dòng trùng `(Order ID, Product ID)`.
   - Dữ liệu mẫu 5 dòng đầu cho Sản phẩm, Khách hàng, Đơn hàng.
6. Bấm **`Xác nhận nhập dữ liệu`** -> chờ hệ thống hoàn tất và hiển thị thẻ kết quả kèm liên kết nhanh tới **Tổng quan**, **Sản phẩm**, **Đơn hàng**, **Quản lý kho**.
7. Vào **Tổng quan**: bộ lọc mặc định **`Tất cả thời gian`** hiển thị đầy đủ doanh thu **59.727.222.326 ₫** và **5.009** đơn hoàn thành (có thể chuyển sang `Hôm nay`, `7 ngày`, `30 ngày` hoặc `Tùy chọn`).
8. Kiểm chứng nghiệp vụ sau import: bán 1 đơn mới tại quầy POS (tồn kho trừ đúng & ghi `BAN_HANG`), hủy đơn mới (hoàn kho đúng), thử hủy đơn lịch sử `CA-2011-100006` (bị chặn `409`), và xuất báo cáo Excel kinh doanh / kho.

---

## 7. Cách phân biệt hai môi trường & Xử lý lỗi thường gặp

- **Phân biệt trực quan:** Trên thanh tiêu đề và màn hình đăng nhập, cổng `8000` hiển thị badge xanh dương **`DEMO`**, cổng `8001` hiển thị badge xanh lá **`SUPERSTORE`** kèm liên kết mở nhanh cổng còn lại.
- **Lỗi `403` khi gọi Import Superstore:** Đang gọi nhầm cổng Demo (`8000`) hoặc đăng nhập bằng tài khoản `STAFF`.
- **Lỗi `409` khi Preview/Confirm Superstore:** Database Superstore đã có dữ liệu nghiệp vụ hoặc lô đã được xác nhận trước đó.
- **Lỗi `422` khi Preview:** File thiếu 1 trong 6 sheet bắt buộc (`Orders`, `LoaiSP`, `NhanVien`, `SanPham`, `KhachHang`, `DonHang`), thiếu cột bắt buộc, hoặc dữ liệu vi phạm kiểu/khóa ngoại.
- **Token bị `401` khi chuyển giữa 8000 và 8001:** Do hai môi trường có hai origin và hai secret/claim `env` độc lập; cần đăng nhập riêng ở mỗi cổng.
