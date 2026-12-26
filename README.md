# Hệ thống RESTful API Quản lý Bán hàng và Tồn kho (IE221)

Đồ án môn **Kỹ thuật lập trình Python (IE221)** – xây dựng hệ thống backend RESTful API phục vụ quản lý bán hàng, tồn kho, nhật ký biến động kho, nhập liệu Excel theo lô và xuất báo cáo Excel đa trang.

> Hệ thống gồm **Backend RESTful API (59 endpoint)**, **giao diện web Mây POS** và **kiến trúc 2 database PostgreSQL Local độc lập** (Demo cổng `8000` & Superstore cổng `8001`) dùng chung một source code.

---

## 1. Giới thiệu bài toán và mục tiêu hệ thống

Các cửa hàng bán lẻ thường gặp sai lệch giữa số lượng hàng bán, tồn kho thực tế và số liệu báo cáo khi thao tác thủ công. Hệ thống được thiết kế nhằm:

- Quản lý tập trung nhân viên, tài khoản, khách hàng, loại sản phẩm, nhà cung cấp, sản phẩm và đơn bán hàng.
- Kiểm soát chặt chẽ tồn kho theo nguyên tắc giao dịch nguyên tử (transaction), khóa dòng (`SELECT ... FOR UPDATE`) và ghi nhận nhật ký biến động bất biến (`lich_su_kho`).
- Hỗ trợ nhập sản phẩm mới và nhập thêm hàng từ file Excel (`.xlsx`) theo quy trình 2 bước **Preview -> Confirm** có mã phiên chống xác nhận nhầm.
- Xuất trực tiếp báo cáo kinh doanh (4 sheet) và báo cáo kho Xuất – Nhập – Tồn (3 sheet) định dạng `.xlsx`.

---

## 2. Các chức năng chính

1. **Xác thực & Quản lý tài khoản**: Đăng nhập JWT Bearer Token, xem thông tin bản thân, đăng ký tài khoản cho nhân viên, phân quyền `ADMIN`/`STAFF`, khóa/mở khóa, đặt lại mật khẩu.
2. **Quản lý danh mục & đối tượng**: CRUD nhân viên (xóa mềm), khách hàng, loại sản phẩm, nhà cung cấp và sản phẩm (không cho sửa tồn kho trực tiếp qua API cập nhật sản phẩm).
3. **Bán hàng & Hủy đơn**: Lập đơn hàng chốt đơn giá tại thời điểm bán, tự động trừ tồn kho; hủy đơn hoàn kho kèm kiểm tra lịch sử `BAN_HANG` và chống hoàn kho 2 lần.
4. **Nhật ký biến động tồn kho & Kiểm kê**: Ghi nhận `TON_DAU`, `NHAP_THU_CONG`, `NHAP_EXCEL`, `BAN_HANG`, `HOAN_HUY_DON`, `DIEU_CHINH`; tra cứu lịch sử và thẻ kho sản phẩm.
5. **Nhập dữ liệu Excel theo lô**: Tải file mẫu, kiểm tra lỗi chi tiết theo dòng/cột, xem trước không thay đổi dữ liệu, xác nhận theo `ma_bam_file` + `ma_phien_preview`, rollback toàn bộ lô khi có lỗi.
6. **Báo cáo JSON & Xuất báo cáo Excel**: Doanh thu, sản phẩm bán chạy, hiệu suất nhân viên, doanh thu theo loại sản phẩm, tồn kho thấp, Xuất – Nhập – Tồn (áp dụng múi giờ nghiệp vụ `Asia/Ho_Chi_Minh`) và xuất file `.xlsx`.

---

## 3. Phân quyền Admin và Staff

| Nhóm chức năng | ADMIN | STAFF |
|---|:---:|:---:|
| Kiểm tra hệ thống (`/api/health`), Đăng nhập, Xem thông tin cá nhân | Có | Có |
| Quản lý tài khoản, nhân viên | Toàn quyền | Không |
| Quản lý khách hàng | Toàn quyền | Xem / Thêm / Sửa |
| Loại sản phẩm, Nhà cung cấp, Sản phẩm | Toàn quyền | Chỉ xem & tìm kiếm |
| Lập đơn hàng & xem đơn hàng | Toàn bộ đơn | Tạo đơn & xem đơn của chính mình |
| Hủy đơn hàng, Nhập kho, Kiểm kê, Nhật ký kho, Import Excel, Báo cáo & Xuất Excel | Toàn quyền | Không |

---

## 4. Công nghệ sử dụng và kiến trúc phân lớp

- **Ngôn ngữ & Framework**: Python 3.12, FastAPI, Uvicorn, Pydantic v2.
- **Cơ sở dữ liệu & ORM**: PostgreSQL (Local và Neon Cloud), SQLAlchemy 2.x, `psycopg` v3 (SQLite chỉ dùng cho unit test độc lập).
- **Bảo mật & Tiện ích**: `PyJWT`, `pwdlib` (Argon2), `openpyxl`, `python-dotenv`, `pytest`.

Hệ thống áp dụng **kiến trúc phân lớp 3 tầng**:

- `routers/` -> Tiếp nhận HTTP request, xác thực JWT, phân quyền và gọi tầng nghiệp vụ.
- `schemas/` -> Kiểm tra dữ liệu đầu vào/đầu ra bằng Pydantic.
- `services/` -> Chứa toàn bộ nghiệp vụ, quản lý transaction, khóa dòng và rollback.
- `models/` -> Ánh xạ 10 bảng cơ sở dữ liệu bằng SQLAlchemy ORM (`tai_khoan`, `nhan_vien`, `khach_hang`, `loai_sp`, `nha_cung_cap`, `san_pham`, `don_hang`, `ctdh`, `lo_import`, `lich_su_kho`).

---

## 5. Cấu trúc thư mục

```text
sales-management-api/
├── app/
│   ├── core/            # Cấu hình, bảo mật JWT/Argon2, ngoại lệ, múi giờ
│   ├── dependencies/    # Dependency xác thực và phân quyền Admin/Staff
│   ├── models/          # 10 model SQLAlchemy ORM
│   ├── routers/         # 13 router FastAPI (59 endpoint)
│   ├── schemas/         # Schema Pydantic request/response
│   ├── services/        # Tầng xử lý nghiệp vụ và xuất/nhập Excel (gồm Import Superstore)
│   ├── database.py      # Engine, SessionLocal, khởi tạo bảng
│   └── main.py          # Điểm khởi chạy ứng dụng FastAPI + phục vụ Mây POS
├── frontend/            # Giao diện web Mây POS (HTML/CSS/ES Modules)
├── scripts/
│   ├── migrate.py       # Nâng cấp cấu trúc CSDL an toàn (không mất dữ liệu)
│   ├── init_superstore_db.py # Khởi tạo 10 bảng + 1 Admin tối thiểu cho DB Superstore
│   ├── run_demo.sh/.py  # Chạy môi trường Demo trên cổng 8000 (.env)
│   ├── run_superstore.sh/.py # Chạy môi trường Superstore trên cổng 8001 (.env.superstore)
│   ├── seed_demo.py     # Nạp dữ liệu demo kịch bản tổng tồn 41
│   ├── seed_superstore.py # Nạp toàn bộ bộ dữ liệu Superstore (tái sử dụng parser chung)
│   └── generate_samples.py # Tạo lại bộ file Excel mẫu import và báo cáo
├── data/
│   ├── Dataset_Superstore.xlsx
│   └── samples/
│       ├── import/      # 5 file Excel mẫu hợp lệ và lỗi
│       └── reports/     # 2 file báo cáo Excel mẫu
├── postman/
│   └── Sales_Management_API.postman_collection.json
├── tests/               # Bộ kiểm thử pytest phân theo nghiệp vụ
├── docs/
│   ├── API.md           # Tài liệu chi tiết 59 endpoint
│   ├── SUPERSTORE_IMPORT.md # Hướng dẫn 2 môi trường Demo/Superstore & Import trên Web
│   └── TESTING.md       # Hướng dẫn kiểm thử pytest và Postman
├── .env.example
├── .env.local.example
├── .env.neon.example
├── .env.superstore.example
├── requirements.txt
└── README.md
```

---

## 6. Yêu cầu môi trường & Cài đặt

- **Python 3.12+** và **PostgreSQL 14+** (khuyến nghị PostgreSQL 16 với mã hóa UTF-8).

### Trên macOS / Linux

```bash
cd sales-management-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Trên Windows (PowerShell)

```powershell
cd sales-management-api
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## 7. Cấu hình `.env` (PostgreSQL Local & Neon)

Một source code duy nhất dùng chung cho cả **PostgreSQL Local** và **PostgreSQL Neon** thông qua biến `DATABASE_URL`. Không đưa file `.env` thật vào Git.

### Cấu hình PostgreSQL Local

```bash
cp .env.local.example .env
```

Ví dụ nội dung `.env` cho máy cục bộ:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/sales_management_demo
JWT_SECRET_KEY=<chuoi-bi-mat-toi-thieu-32-ky-tu>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
APP_TIMEZONE=Asia/Ho_Chi_Minh
```

### Cấu hình PostgreSQL Neon

```bash
cp .env.neon.example .env
```

Ví dụ `DATABASE_URL` kết nối trực tiếp (Direct Connection) tới Neon:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@<neon-host>/<database>?sslmode=require
```

---

## 8. Khởi tạo cơ sở dữ liệu, Migration và Nạp dữ liệu

Chạy toàn bộ các lệnh từ thư mục gốc `sales-management-api/` (không cần cấu hình `PYTHONPATH`).

### 8.1. Phân biệt 3 thao tác dữ liệu

| Lệnh | Mục đích | Có xóa dữ liệu cũ không? |
|---|---|---|
| `python -m app.database` | Tạo đầy đủ 10 bảng cho database trống mới | Không |
| `python -m scripts.migrate` | Nâng cấp database cũ (8 bảng hoặc 10 bảng cũ) lên chuẩn mới | **Không** (idempotent) |
| `python -m scripts.seed_demo` | Nạp dữ liệu demo phục vụ kịch bản tổng tồn 41 | Không (chỉ xóa khi kèm `--reset` trên DB demo local) |
| `python -m scripts.seed_superstore` | Nạp toàn bộ `data/Dataset_Superstore.xlsx` | **CÓ** (`TRUNCATE ... CASCADE`) |

> **Cảnh báo an toàn:** Tuyệt đối **không** chạy `scripts.seed_superstore` hoặc `scripts.seed_demo --reset` trên cơ sở dữ liệu sản xuất / Neon đang có dữ liệu vận hành.

### 8.2. Khởi tạo database mới và nạp dữ liệu demo (khuyến nghị khi trình diễn)

```bash
# 1. Tạo đủ 10 bảng
python -m app.database

# 2. Kiểm tra/đảm bảo đầy đủ cột và CHECK constraint
python -m scripts.migrate

# 3. Nạp dữ liệu demo (OFF-BI-10003350 tồn 10, TEC-AC-10003063 tồn 12, admin_01, staff_01, NV003, KH001, KH002)
python -m scripts.seed_demo
```

### 8.3. Nâng cấp database có sẵn (không mất dữ liệu)

```bash
# Xem trước DDL PostgreSQL (không kết nối CSDL)
python -m scripts.migrate --print-sql

# Nâng cấp cấu trúc và khởi tạo tồn đầu cho sản phẩm chưa có lịch sử
python -m scripts.migrate --init-opening-stock
```

### 8.4. Nạp bộ dữ liệu Superstore (trên database thử nghiệm trống)

```bash
python -m scripts.seed_superstore
python -m scripts.migrate --init-opening-stock
```

### 8.5. Tái tạo bộ file Excel mẫu (tùy chọn)

```bash
python -m scripts.generate_samples
```

---

## 9. Khởi chạy FastAPI & Kiểm tra nhanh

```bash
uvicorn app.main:app --reload
```

- **Swagger UI (tài liệu tương tác):** `http://127.0.0.1:8000/docs`
- **Health Check:** `GET http://127.0.0.1:8000/api/health`
- **Tài khoản demo mặc định:** `admin_01` / `Admin@123` (ADMIN) và `staff_01` / `Staff@123` (STAFF).

### Kiểm thử nhanh bằng pytest

```bash
# Chạy kiểm thử trên SQLite độc lập
python -m pytest -v

# Chạy kiểm thử đầy đủ trên PostgreSQL thử nghiệm (khi thiết lập socket)
TV2_TEST_PG_SOCKET=/path/to/pg_socket python -m pytest -v
```

---

## 10. Tài liệu liên quan

- [Tài liệu API chi tiết (59 endpoint)](docs/API.md)
- [Hướng dẫn 2 môi trường Demo/Superstore & Import Dataset Superstore trên Web](docs/SUPERSTORE_IMPORT.md)
- [Hướng dẫn kiểm thử pytest, đồng thời & Postman](docs/TESTING.md)
- Bộ Postman Collection tổng hợp: `postman/Sales_Management_API.postman_collection.json`

## 11. Chạy đồng thời hai môi trường Demo (8000) và Superstore (8001)

Hệ thống hỗ trợ chạy song song hai môi trường PostgreSQL Local độc lập trên cùng một mã nguồn:

- **Môi trường Demo (cổng 8000, file `.env`, DB `sales_management_demo`):**
  ```bash
  ./scripts/run_demo.sh
  # hoặc: .venv/bin/python -m scripts.run_demo
  ```
- **Môi trường Superstore (cổng 8001, file `.env.superstore`, DB `sales_management_superstore`):**
  ```bash
  # Khởi tạo 10 bảng + 1 Admin tối thiểu (chỉ cần chạy lần đầu, an toàn khi chạy lại)
  .venv/bin/python -m scripts.init_superstore_db
  # Khởi chạy server cổng 8001
  ./scripts/run_superstore.sh
  # hoặc: .venv/bin/python -m scripts.run_superstore
  ```

Truy cập `http://127.0.0.1:8001/`, đăng nhập `admin_01` / `Admin@123`, vào **Nhập Excel -> Import Dataset Superstore** để tải lên `data/Dataset_Superstore.xlsx`, xem trước thống kê trực tiếp và xác nhận nhập dữ liệu. Xem hướng dẫn đầy đủ tại [docs/SUPERSTORE_IMPORT.md](docs/SUPERSTORE_IMPORT.md).

## Giao diện Mây POS

Chạy trong thư mục chứa `app/` và `frontend/` với môi trường Python đã kích hoạt.
Dùng cấu hình PostgreSQL local ở mục 7. Nếu đã có dữ liệu, giữ nguyên `.env` và không nạp lại dữ liệu.

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Mở [Mây POS](http://127.0.0.1:8000/) hoặc [Swagger](http://127.0.0.1:8000/docs).
FastAPI phục vụ cả giao diện và API trên cùng cổng. Không cần Node.js hay tên miền.
Trình duyệt lưu token trong phiên của tab. Giỏ hàng chỉ lưu trong bộ nhớ, tải lại trang sẽ xóa giỏ.

- Admin vào Tổng quan. Staff vào Bán hàng và chỉ thấy các chức năng dành cho nhân viên.
- Tại quầy, dùng F3 tìm sản phẩm và F4 tìm khách theo tên, mã hoặc điện thoại. Để trống ô tìm kiếm để chọn Khách lẻ. Đơn khách lẻ gửi `ma_kh: null`.
- Nút Tạo đơn hàng ghi đơn và trừ tồn kho ngay trên CSDL mà backend đang dùng.
- Khi nhập Excel, chọn loại lô rồi tải mẫu, xem trước và kiểm tra các dòng trước khi xác nhận. Báo cáo có thể tải về dạng Excel.
- Để chạy lại với dữ liệu mới, dùng một database demo riêng. Không dùng lệnh reset trên database đang làm việc.

Giao diện dùng các biểu tượng Lucide được đóng gói tại `frontend/icons.svg`. Xem `frontend/LUCIDE-LICENSE.txt`.
