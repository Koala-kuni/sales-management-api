# Hướng dẫn Kiểm thử – Hệ thống Quản lý Bán hàng và Tồn kho (IE221)

Tài liệu hướng dẫn chạy bộ kiểm thử tự động (`pytest`) trên SQLite & PostgreSQL Local độc lập và kiểm thử API/Demo bằng Postman Collection tổng hợp.

---

## 1. Chiến lược kiểm thử

- **Unit & API test (SQLite trong RAM):** Chạy nhanh toàn bộ luồng xác thực, phân quyền, CRUD, tồn kho, Import Superstore, Export Excel, kiểm tra 55 API OpenAPI, Frontend và mô phỏng 2 kịch bản Postman.
- **Integration, Migration & Concurrency test (PostgreSQL 16 Local độc lập):** Mỗi ca kiểm thử tạo 1 schema tạm riêng và tự xóa trong `finally`, tuyệt đối không chạm dữ liệu database thật; kiểm chứng đầy đủ `SELECT ... FOR UPDATE`, tranh chấp đồng thời (mua/hủy đơn, nhập kho, Superstore preview/confirm), múi giờ PostgreSQL và CHECK constraint.
- **Postman Collection tổng hợp:** `postman/Sales_Management_API.postman_collection.json` (Base URL duy nhất `http://127.0.0.1:8000`, **17 folder**, **90 request**, bao phủ **55/55 – 100%** endpoint nghiệp vụ).

---

## 2. Chạy kiểm thử tự động bằng `pytest`

### 2.1. Thu thập và chạy trên SQLite độc lập

```bash
# Kiểm tra danh sách test được thu thập
.venv/bin/python -m pytest --collect-only -q

# Chạy toàn bộ test trên SQLite (các test chuyên biệt PostgreSQL tự động skip)
.venv/bin/python -m pytest -v
```

### 2.2. Chạy theo từng nhóm chức năng

```bash
.venv/bin/python -m pytest tests/test_auth.py tests/test_frontend.py -v
.venv/bin/python -m pytest tests/test_kho.py tests/test_don_hang.py -v
.venv/bin/python -m pytest tests/test_import_excel.py tests/test_superstore_import.py -v
.venv/bin/python -m pytest tests/test_bao_cao.py tests/test_export_excel.py -v
.venv/bin/python -m pytest tests/test_migration.py tests/test_integration.py tests/test_postman.py -v
```

### 2.3. Chạy đầy đủ 100% test trên PostgreSQL Local độc lập

Có thể truyền biến `TEST_PG_URL` (TCP tới container/instance PostgreSQL thử nghiệm) hoặc `TV2_TEST_PG_SOCKET` (Unix socket):

```bash
# Cách 1: Dùng container PostgreSQL 16 tạm hoàn toàn cô lập (khuyến nghị)
docker run --rm -d --name ie221-pg-pytest -p 127.0.0.1:5439:5432 \
  -e POSTGRES_USER=tv2 -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16

TEST_PG_URL="postgresql+psycopg://tv2@127.0.0.1:5439/postgres" .venv/bin/python -m pytest -v

docker rm -f ie221-pg-pytest

# Cách 2: Dùng Unix socket PostgreSQL thử nghiệm
TV2_TEST_PG_SOCKET=/path/to/pg_socket .venv/bin/python -m pytest -v
```

---

## 3. Kiểm thử bằng Postman Desktop

### 3.1. Import Collection và cấu hình Working Directory

1. Khởi chạy ứng dụng duy nhất tại cổng `8000`:
   ```bash
   ./scripts/run.sh
   ```
2. Mở Postman → **Import** → chọn `postman/Sales_Management_API.postman_collection.json`.
3. Vào **Settings → General → Working Directory** và chọn thư mục gốc `sales-management-api/` để các request upload Excel nhận đúng đường dẫn `data/Dataset_Superstore.xlsx` và `data/samples/import/mau_sai_cau_truc_cot.xlsx`.

### 3.2. Biến Collection chính

- `baseUrl`: `http://127.0.0.1:8000`
- `adminUsername` / `adminPassword`: `admin_01` / `Admin@123`
- `staffUsername` / `staffPassword`: `staff_01` / `Staff@123`
- `adminToken`, `staffToken`: để trống mặc định, tự động lưu sau khi chạy request đăng nhập.
- Biến Import Superstore: `superstoreMaLo`, `superstoreMaBam`, `superstoreMaPhien`.
- Biến động cho kịch bản Demo: `demoMaSanPham`, `demoTonBanDau`, `demoMaKhachHang`, `demoMaDonHangMoi`.

### 3.3. Hai kịch bản Demo tách biệt trong Postman

#### Kịch bản 1 — Folder `15. Kịch bản 1 – Import Dataset Superstore lần đầu` (8 bước)
Chạy trên database PostgreSQL Local sạch mới khởi tạo 10 bảng + 1 Admin tối thiểu (`python -m scripts.init_superstore_db`):
1. `01–03`: Health Check (`200`), đăng nhập Admin tối thiểu (`200`), xác nhận bảng sản phẩm đang trống (`[]`).
2. `04`: Preview file lỗi thiếu 6 sheet (`422`), không ghi dữ liệu.
3. `05`: Preview `data/Dataset_Superstore.xlsx` hợp lệ (`200`, đúng 1.862 SP, 793 KH, 5.009 ĐH, 9.986 CTDH, tổng tồn 487.913, doanh thu 59.727.222.326 VNĐ).
4. `06–08`: Confirm nạp trọn vẹn (`200`, tạo 1.862 `TON_DAU`), Confirm lặp bị chặn (`409`), xem chi tiết lịch sử lô (`CONFIRMED`).

#### Kịch bản 2 — Folder `16. Kịch bản 2 – Demo nghiệp vụ sau Import Superstore` (16 bước)
Chạy lặp lại ổn định trên database đã có dữ liệu Superstore nhờ dùng biến động lấy trực tiếp từ response thực tế:
1. `01–03`: Đăng nhập Admin & Staff; kiểm tra Staff bị chặn Import Superstore (`403`).
2. `04–05`: Lấy sản phẩm đầu tiên (`demoMaSanPham`, `demoTonBanDau`) và khách hàng đầu tiên (`demoMaKhachHang`).
3. `06–10`: Nhập kho thủ công `+5`, Staff tạo đơn mới bán `2` (Pre-request sinh mã đơn động `DH-DEMO-...`), kiểm tra tồn giảm đúng `-2`, Admin hủy đơn hoàn kho (`200`), hủy lại lần 2 bị chặn (`409`).
4. `11–12`: Điều chỉnh kiểm kê `-1` và đối chiếu thẻ kho cân đối (`ton_cuoi_ky === ton_hien_tai`).
5. `13–16`: Chặn hủy đơn lịch sử Superstore `CA-2011-100006` (`409`), kiểm tra doanh thu 2011–2014 (`59.727.222.326 VNĐ`), xuất Excel báo cáo kinh doanh (4 sheet) và báo cáo kho (3 sheet).

---

### 3.4. Chạy toàn bộ collection

Chỉ chạy trên **database thử nghiệm mới** đã khởi tạo 10 bảng và Admin tối thiểu. Kiểm tra ứng dụng đang trỏ đúng database thử nghiệm trước khi chạy. Collection tạo, sửa, xóa các bản ghi thử và điều chỉnh tồn kho. Không chạy trên dữ liệu cần giữ nguyên.

1. Nhập lại file collection mới. Giữ nguyên thứ tự **15 → 16 → 00 đến 14**, chạy một lượt. Folder 15 kiểm tra file lỗi và nhập lần đầu. Folder 16 lấy mã khách hàng thật để Folder 09 và 14 sử dụng.
2. Folder 11 đọc lô đã xác nhận rồi kiểm tra máy chủ chặn xem trước và xác nhận trùng bằng HTTP 409. Kiểm tra file thiếu sheet trả 422 thuộc Folder 15, trước khi nạp dữ liệu.
3. Nếu dùng Newman, từ thư mục gốc dự án chạy lệnh sau khi khởi động máy chủ thử nghiệm.

```bash
newman run postman/Sales_Management_API.postman_collection.json --bail
```

Kết quả chuẩn gồm 90 request, 90 test script và 93 assertion thành công. Để chạy lại toàn bộ, dùng database thử nghiệm mới vì một số mã CRUD được tạo cố định. Không reset database đang sử dụng.

**Khi đã nhập Superstore**, chỉ dùng Folder 16 để demo trên bản dữ liệu cho phép thay đổi. Mỗi lần chạy tạo một đơn đã hủy và tăng tồn ròng 4 đơn vị của sản phẩm được chọn. Nếu chỉ cần xem lịch sử, đăng nhập Admin rồi dùng hai request GET đầu Folder 11.

### 3.5. Giới hạn của công cụ nạp dữ liệu thử

`scripts/seed_superstore.py` chỉ nhận PostgreSQL Local qua localhost, 127.0.0.1 hoặc ::1 với tên database kết thúc bằng `_test`. Script kiểm tra kết nối thực tế và từ chối nếu bất kỳ bảng ứng dụng nào đã có dữ liệu. Script không xóa dữ liệu, chỉ nạp 8 bảng và không thay thế quy trình Import qua API.

---

## 4. Xử lý lỗi thường gặp

- **`ModuleNotFoundError: No module named 'app'`**: Chạy lệnh bằng cú pháp module từ thư mục gốc (`python -m app.database`, `python -m scripts.init_superstore_db`, `python -m scripts.run`).
- **Lỗi `409` khi Preview/Confirm Superstore**: Database đã có dữ liệu nghiệp vụ hoặc lô đã được xác nhận trước đó; chỉ Import Superstore một lần trên database sạch.
- **Lỗi `403` khi Preview/Confirm Superstore**: Tài khoản đang đăng nhập là `STAFF` hoặc kết nối CSDL không phải PostgreSQL Local / sai tên `SUPERSTORE_DATABASE_NAME`.
- **Postman báo không tìm thấy file `.xlsx`**: Kiểm tra **Working Directory** của Postman đã trỏ về `sales-management-api/` chưa.

- **Lỗi `400` khi xuất báo cáo kho cho ngày quá khứ (hoặc `409` khi thiếu hoàn toàn lịch sử tồn đầu):** Ngày yêu cầu sớm hơn mốc có dữ liệu lịch sử kho đáng tin cậy -> chọn `tu_ngay` từ mốc sớm nhất được API thông báo (hoặc gọi `POST /api/inventory/init-opening-stock` nếu thiếu tồn đầu).
