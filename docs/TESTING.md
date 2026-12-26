# Hướng dẫn Kiểm thử – Hệ thống Quản lý Bán hàng và Tồn kho (IE221)

Tài liệu hướng dẫn chạy bộ kiểm thử tự động (`pytest`), kiểm thử đồng thời trên PostgreSQL và kiểm thử thủ công/demo bằng Postman Collection.

---

## 1. Chiến lược kiểm thử

Bộ kiểm thử được tổ chức theo chức năng nghiệp vụ trong thư mục `tests/`:

- **Unit & API test (SQLite độc lập):** Chạy nhanh mọi luồng nghiệp vụ, xác thực, phân quyền, kiểm tra dữ liệu, import/export Excel và kịch bản tổng tồn 41.
- **Integration & Concurrency test (PostgreSQL local độc lập):** Kiểm chứng đầy đủ `SELECT ... FOR UPDATE`, tranh chấp đồng thời giữa mua/hủy/nhập/preview/confirm, múi giờ session PostgreSQL, CHECK constraint và chuỗi CLI script.
- **Postman Collection tổng hợp:** `postman/Sales_Management_API.postman_collection.json` bao phủ 100% (59/59) endpoint nghiệp vụ kèm kịch bản **DEMO – Tổng tồn 41 (21 bước)** ở Folder 15 và kịch bản **Import Superstore** độc lập ở Folder 16.

---

## 2. Chạy kiểm thử tự động bằng `pytest`

### 2.1. Chạy trên SQLite độc lập (mặc định)

```bash
# Kiểm tra danh sách toàn bộ test được thu thập
python -m pytest --collect-only -q

# Chạy toàn bộ test (các test chuyên biệt PostgreSQL tự động skip)
python -m pytest -v
```

### 2.2. Chạy theo từng module nghiệp vụ

```bash
python -m pytest tests/test_auth.py -v
python -m pytest tests/test_kho.py -v
python -m pytest tests/test_don_hang.py -v
python -m pytest tests/test_import_excel.py tests/test_superstore_import.py -v
python -m pytest tests/test_bao_cao.py tests/test_export_excel.py -v
python -m pytest tests/test_migration.py -v
python -m pytest tests/test_integration.py tests/test_postman.py -v
```

### 2.3. Chạy đầy đủ trên PostgreSQL local độc lập

Cung cấp đường dẫn thư mục Unix socket của instance PostgreSQL thử nghiệm qua biến `TV2_TEST_PG_SOCKET` (mỗi test tự động tạo một schema riêng và xóa sạch sau khi kết thúc, không ảnh hưởng database demo):

```bash
TV2_TEST_PG_SOCKET=/tmp/pg_test_socket python -m pytest -v
```

### 2.4. Chạy lặp kiểm thử đồng thời (Concurrency)

```bash
for i in $(seq 1 20); do
  echo "=== Vòng $i ==="
  TV2_TEST_PG_SOCKET=/tmp/pg_test_socket python -m pytest tests/test_concurrency.py -q || break
done
```

---

## 3. Kiểm thử bằng Postman Desktop

### 3.1. Import Collection và cấu hình Working Directory

1. Khởi chạy API trên database demo:
   ```bash
   python -m app.database
   python -m scripts.migrate
   python -m scripts.seed_demo
   uvicorn app.main:app --reload
   ```
2. Mở Postman -> **Import** -> chọn `postman/Sales_Management_API.postman_collection.json`.
3. Vào **Settings -> General -> Working Directory** và chọn thư mục gốc `sales-management-api/` để các request upload Excel nhận đúng đường dẫn tương đối `data/samples/import/...`.

### 3.2. Biến Collection quan trọng

Collection sử dụng **Collection Variables** (không cần file Environment riêng):

- `baseUrl`: `http://127.0.0.1:8000`
- `adminUsername` / `adminPassword`: `admin_01` / `Admin@123`
- `staffUsername` / `staffPassword`: `staff_01` / `Staff@123`
- `adminToken`, `staffToken`: để trống mặc định, tự động cập nhật sau khi chạy request đăng nhập.
- Biến tách riêng cho Import SP (`maLoSanPham`, `maBamSanPham`, `maPhienSanPham`), Import Nhập kho (`maLoNhapKho`, `maBamNhapKho`, `maPhienNhapKho`), kịch bản DEMO (`demoMaLoNhapKho`, `demoMaBamNhapKho`, `demoMaPhienNhapKho`, `demoMaDonHang01`, `demoMaDonHang02`) và môi trường Superstore (`superstoreBaseUrl = http://127.0.0.1:8001`, `superstoreAdminToken`, `superstoreStaffToken`, `superstoreMaLo`, `superstoreMaBam`, `superstoreMaPhien`).

### 3.3. Bộ file Excel mẫu trong `data/samples/import/`

| File | Mục đích | Kết quả kỳ vọng |
|---|---|---|
| `mau_tao_san_pham_hop_le.xlsx` | Tạo 3 sản phẩm mới (`SP-EXCEL-001..003`) | HTTP 200 (Preview & Confirm) |
| `mau_tao_san_pham_loi.xlsx` | Trùng mã, sai FK, đơn giá âm, tồn âm, thiếu dữ liệu | HTTP 422 (báo lỗi theo dòng/cột) |
| `mau_nhap_them_hang_hop_le.xlsx` | Nhập `+20` cho `OFF-BI-10003350`, `+5` cho `TEC-AC-10003063` | HTTP 200 (lô `LO-01`) |
| `mau_nhap_them_hang_loi.xlsx` | Dòng 2 hợp lệ, dòng 3 số lượng âm `-5` | HTTP 422, rollback toàn bộ lô |
| `mau_sai_cau_truc_cot.xlsx` | Thiếu cột chuẩn theo mẫu | HTTP 422 |

---

## 4. Kịch bản DEMO – Tổng tồn 41 (Folder `15. DEMO – Tổng tồn 41`)

Chạy tuần tự 21 bước trong folder `15. DEMO – Tổng tồn 41` trên database demo sạch:

| Bước | Hành động | Endpoint | Kết quả mong đợi |
|---:|---|---|---|
| 01–02 | Đăng nhập Admin & Staff | `POST /api/auth/login` | HTTP 200, tự lưu `adminToken` và `staffToken` |
| 03–04 | Kiểm tra tồn ban đầu 2 sản phẩm | `GET /api/products/{ma_sp}` | `OFF-BI-10003350 = 10`, `TEC-AC-10003063 = 12` |
| 05 | Kiểm tra lịch sử tồn đầu | `GET /api/inventory/history?loai_giao_dich=TON_DAU` | Có đủ bản ghi `TON_DAU` cho 2 sản phẩm |
| 06 | Tải mẫu Excel nhập kho | `GET /api/imports/templates/restock` | HTTP 200, tải được `.xlsx` |
| 07–08 | Preview file lỗi `-5` & kiểm tra tồn | `POST /api/imports/restock/preview` | HTTP 422; tồn `OFF-BI-10003350` giữ nguyên `10` |
| 09–10 | Preview & Confirm file hợp lệ (`LO-01`) | `POST .../restock/preview` -> `.../confirm` | HTTP 200, trạng thái `CONFIRMED` |
| 11 | Kiểm tra kết quả lô `LO-01` | `GET /api/imports/LO-01` | `OFF-BI-10003350 = 30`, `TEC-AC-10003063 = 17` |
| 12 | Confirm lại lô `LO-01` | `POST /api/imports/LO-01/confirm` | HTTP 409 (chống nhập trùng) |
| 13 | Staff tạo `DH-01` bán `6` `OFF-BI-10003350` | `POST /api/orders` | HTTP 201, thành tiền `900.000 VNĐ`, tồn còn `24` |
| 14 | Staff tạo `DH-02` bán `2` `OFF-BI-10003350` | `POST /api/orders` | HTTP 201, tồn còn `22` |
| 15 | Admin hủy `DH-02` | `PUT /api/orders/DH-02/cancel` | HTTP 200, hoàn kho `+2`, tồn về `24` |
| 16 | Hủy lại `DH-02` lần hai | `PUT /api/orders/DH-02/cancel` | HTTP 409 (chống hoàn kho 2 lần) |
| 17–18 | Nhật ký & Thẻ kho `OFF-BI-10003350` | `GET /api/inventory/history` & `.../card` | 5 giao dịch (`+10, +20, -6, -2, +2`), tồn cuối = **24** |
| 19 | Báo cáo kho JSON | `GET /api/reports/inventory` | `24 + 17 = 41` (tổng tồn cuối = **41**) |
| 20 | Xuất Excel báo cáo kho (3 sheet) | `GET /api/reports/export/inventory` | File `.xlsx` khớp tổng tồn cuối = **41** |
| 21 | Xuất Excel báo cáo kinh doanh (4 sheet) | `GET /api/reports/export/business` | File `.xlsx` khớp doanh thu = **900.000 VNĐ** |

---

## 4.1. Kịch bản Import Superstore trên Postman (Folder `16. Import Superstore`)

Chạy trên server Superstore (`http://127.0.0.1:8001`, database `sales_management_superstore` sạch mới khởi tạo qua `python -m scripts.init_superstore_db`):

1. `01–02`: Health Check xác nhận `environment = "superstore"` và đăng nhập `admin_01` lấy `superstoreAdminToken`.
2. `03–04`: Kiểm tra Demo (`8000`) chặn Import Superstore (`403`) và file thiếu 6 sheet bị báo lỗi (`422`).
3. `05–07`: Preview `data/Dataset_Superstore.xlsx` (kiểm tra đúng 1.862 SP, 793 KH, 5.009 đơn, tổng tồn 487.913, doanh thu 59.727.222.326 VNĐ), Confirm nạp toàn bộ + 1.862 `TON_DAU`, và xác nhận lại bị chặn `409`.
4. `08–17`: Đăng nhập Staff sau import, kiểm tra Staff bị chặn `403`, kiểm tra Sản phẩm/Khách hàng/Đơn hàng/Doanh thu/Tồn đầu, xác nhận hủy đơn lịch sử `CA-2011-100006` bị chặn `409`, và xuất Excel kinh doanh & kho.

---

## 5. Chạy lại demo từ đầu & Phân biệt dữ liệu

### Làm sạch và nạp lại database demo (chỉ cho phép trên DB demo/test local)

```bash
python -m scripts.seed_demo --reset
```

### Phân biệt dữ liệu Demo và dữ liệu Superstore

- **Dữ liệu Demo (`python -m scripts.seed_demo`)**: Gọn nhẹ (2 sản phẩm nghiệm thu + 3 nhân viên + 2 khách hàng + danh mục khớp bộ file mẫu), phù hợp chạy folder `15. DEMO – Tổng tồn 41` và kiểm thử từng API.
- **Dữ liệu Superstore (`python -m scripts.seed_superstore`)**: Bộ dữ liệu quy mô lớn (**1.862** sản phẩm, **5.009** đơn hàng lịch sử 2011–2014, **9.986** dòng chi tiết, tổng tồn **487.913**, tổng doanh thu **59.727.222.326 VNĐ**), phù hợp kiểm chứng hiệu năng truy vấn và báo cáo quy mô lớn (đơn lịch sử không có `BAN_HANG` nên bị chặn hủy `409`).

---

## 6. Xử lý lỗi thường gặp

- **`ModuleNotFoundError: No module named 'app'`**: Chạy lệnh từ thư mục gốc `sales-management-api/` bằng cú pháp module (`python -m app.database`, `python -m scripts.migrate`).
- **Postman báo không tìm thấy file `.xlsx`**: Chưa đặt **Working Directory** của Postman về thư mục gốc `sales-management-api/`, hoặc có thể chọn trực tiếp file trong `data/samples/import/` ở tab **Body -> form-data**.
- **Lỗi `409` khi Confirm lô import**: Tồn kho đã thay đổi sau khi preview hoặc đang gửi `ma_phien_preview` cũ -> chạy lại bước Preview để lấy phiên mới nhất.
- **Lỗi `400` khi xuất báo cáo kho cho ngày quá khứ (hoặc `409` khi thiếu hoàn toàn lịch sử tồn đầu):** Ngày yêu cầu sớm hơn mốc có dữ liệu lịch sử kho đáng tin cậy -> chọn `tu_ngay` từ mốc sớm nhất được API thông báo (hoặc gọi `POST /api/inventory/init-opening-stock` nếu thiếu tồn đầu).
