# Hệ thống RESTful API & Mây POS – Quản lý Bán hàng và Tồn kho (IE221)

Đồ án môn **Kỹ thuật lập trình Python (IE221)** – xây dựng hệ thống quản lý bán hàng, tồn kho, nhật ký biến động kho, Import Dataset Superstore và xuất báo cáo Excel đa trang kèm giao diện web **Mây POS**.

> Kiến trúc vận hành thống nhất: **duy nhất 1 ứng dụng FastAPI trên cổng `8000`**, **1 database PostgreSQL Local**, **55 RESTful API** thuộc **12 nhóm chức năng**, **10 bảng cơ sở dữ liệu** và **giao diện web Mây POS** dùng chung origin `http://127.0.0.1:8000/`.

---

## 1. Giới thiệu bài toán và mục tiêu hệ thống

- Quản lý tập trung nhân viên, tài khoản, khách hàng, loại sản phẩm, nhà cung cấp, sản phẩm và đơn bán hàng.
- Kiểm soát tồn kho nguyên tử theo giao dịch (`transaction`), khóa dòng (`SELECT ... FOR UPDATE`) và nhật ký biến động bất biến (`lich_su_kho`).
- Cho phép Quản trị viên (Admin) nạp trực tiếp bộ dữ liệu chuẩn `data/Dataset_Superstore.xlsx` (**1.862** sản phẩm, **793** khách hàng, **5.009** đơn hàng, **9.986** chi tiết đơn hàng) qua quy trình 2 bước **Preview -> Confirm** có mã băm SHA-256 và mã phiên UUID.
- Xuất trực tiếp báo cáo kinh doanh (4 sheet) và báo cáo kho Xuất – Nhập – Tồn (3 sheet) định dạng `.xlsx`.

---

## 2. Các chức năng chính

1. **Xác thực & Quản lý tài khoản**: Đăng nhập JWT Bearer Token (`HS256`), băm mật khẩu Argon2, xem thông tin bản thân, đăng ký tài khoản cho nhân viên, phân quyền `ADMIN`/`STAFF`, khóa/mở khóa, đặt lại mật khẩu.
2. **Quản lý danh mục & đối tượng**: CRUD nhân viên (xóa mềm), khách hàng, loại sản phẩm, nhà cung cấp và sản phẩm (cấm sửa tồn kho trực tiếp qua `PUT /api/products/{ma_sp}`).
3. **Bán hàng & Hủy đơn**: Lập đơn bán hàng chốt giá tại thời điểm bán, tự động trừ tồn kho; hủy đơn hoàn kho kèm kiểm tra lịch sử `BAN_HANG` và chống hoàn kho 2 lần (chặn hủy đơn lịch sử Superstore).
4. **Nhập kho thủ công, Kiểm kê & Nhật ký kho**: Hỗ trợ `TON_DAU`, `NHAP_THU_CONG`, `BAN_HANG`, `HOAN_HUY_DON`, `DIEU_CHINH`; tra cứu lịch sử kho và thẻ kho từng sản phẩm.
5. **Import Dataset Superstore (`.xlsx`)**: Kiểm tra cấu trúc 6 sheet chuẩn, quy đổi VNĐ (`1 USD = 26.000 VNĐ`), xem trước thống kê & dữ liệu mẫu không thay đổi CSDL, xác nhận nạp toàn bộ 8 bảng + khởi tạo `TON_DAU` trong 1 transaction, rollback nếu lỗi, tra cứu lịch sử lô import.
6. **Báo cáo JSON & Xuất báo cáo Excel**: Doanh thu, sản phẩm bán chạy, hiệu suất nhân viên, doanh thu theo loại sản phẩm, hàng tồn thấp, Xuất – Nhập – Tồn (múi giờ `Asia/Ho_Chi_Minh`) và tải trực tiếp file `.xlsx`.

---

## 3. Phân quyền Admin và Staff

| Nhóm chức năng | ADMIN | STAFF |
|---|:---:|:---:|
| Kiểm tra hệ thống (`/api/health`), Đăng nhập, Xem thông tin cá nhân | Có | Có |
| Quản lý tài khoản, nhân viên | Toàn quyền | Không |
| Quản lý khách hàng | Toàn quyền | Xem / Thêm / Sửa |
| Loại sản phẩm, Nhà cung cấp, Sản phẩm | Toàn quyền | Chỉ xem & tìm kiếm |
| Lập đơn hàng & xem đơn hàng | Toàn bộ đơn | Tạo đơn & xem đơn của chính mình |
| Hủy đơn hàng, Nhập kho thủ công, Kiểm kê, Nhật ký kho, Import Superstore, Báo cáo & Xuất Excel | Toàn quyền | Không |

---

## 4. Công nghệ sử dụng và kiến trúc phân lớp

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, `psycopg` v3, `PyJWT`, `pwdlib` (Argon2), `openpyxl`, `python-dotenv`.
- **Cơ sở dữ liệu**: PostgreSQL Local (khuyến nghị PostgreSQL 16, UTF-8). SQLite chỉ dùng cho unit test độc lập.
- **Frontend**: Mây POS (HTML5, CSS3, Vanilla ES Modules, biểu tượng Lucide đóng gói tại `frontend/icons.svg`, không cần Node.js).
- **Kiểm thử**: `pytest` (SQLite & PostgreSQL Local) và Postman Collection v2.1.

Hệ thống áp dụng **kiến trúc phân lớp 3 tầng** kết hợp đầy đủ các nguyên lý OOP (đóng gói, kế thừa, đa hình, trừu tượng hóa `DichVuCoSo(ABC)`, `Custom Exception`):

- `app/routers/` -> Tiếp nhận HTTP request, xác thực JWT, phân quyền và gọi tầng service.
- `app/schemas/` -> Kiểm tra dữ liệu đầu vào/đầu ra bằng Pydantic.
- `app/services/` -> Nghiệp vụ cốt lõi, quản lý transaction, khóa dòng `FOR UPDATE`, rollback, Import Superstore & Export Excel.
- `app/models/` -> Ánh xạ 10 bảng cơ sở dữ liệu bằng SQLAlchemy ORM.

---

## 5. Cấu trúc thư mục

```text
sales-management-api/
├── app/
│   ├── core/            # Cấu hình .env, bảo mật JWT/Argon2, ngoại lệ, múi giờ
│   ├── dependencies/    # Dependency xác thực và phân quyền Admin/Staff
│   ├── models/          # 10 model SQLAlchemy ORM
│   ├── routers/         # 13 router FastAPI (55 endpoint, 12 nhóm)
│   ├── schemas/         # Schema Pydantic request/response
│   ├── services/        # Tầng dịch vụ nghiệp vụ, Import Superstore & Export Excel
│   ├── database.py      # Engine, SessionLocal, khởi tạo 10 bảng
│   └── main.py          # Điểm khởi chạy FastAPI + phục vụ Mây POS (cổng 8000)
├── frontend/            # Giao diện web Mây POS (HTML/CSS/ES Modules)
├── scripts/
│   ├── init_superstore_db.py # Tạo 10 bảng + 1 Admin tối thiểu (idempotent)
│   ├── run.sh / run.py       # Khởi chạy server duy nhất tại http://127.0.0.1:8000/
│   ├── migrate.py            # Nâng cấp cấu trúc CSDL an toàn (không mất dữ liệu)
│   ├── seed_superstore.py    # Script CLI nạp trực tiếp Dataset_Superstore.xlsx (chỉ PostgreSQL Local trống có đuôi _test)
│   └── generate_samples.py   # Tái tạo 2 file báo cáo Excel mẫu trên SQLite RAM
├── data/
│   ├── Dataset_Superstore.xlsx
│   └── samples/reports/
├── postman/
│   └── Sales_Management_API.postman_collection.json
├── tests/               # Bộ kiểm thử pytest (SQLite & PostgreSQL Local)
├── docs/
│   ├── API.md                 # Tài liệu chi tiết 55 endpoint
│   ├── SUPERSTORE_IMPORT.md   # Hướng dẫn khởi tạo & Import Dataset Superstore
│   └── TESTING.md             # Hướng dẫn kiểm thử Pytest & Postman
├── .env.example
├── requirements.txt
└── README.md
```

---

## 6. Yêu cầu môi trường & Cài đặt

- **Python 3.12+** và **PostgreSQL 14+** (khuyến nghị PostgreSQL 16 Local với mã hóa UTF-8).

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

## 7. Cấu hình `.env` (PostgreSQL Local)

Sao chép file mẫu `.env.example` thành `.env` và điền thông tin kết nối PostgreSQL Local:

```bash
cp .env.example .env
```

Nội dung mẫu:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:5432/sales_management_superstore
JWT_SECRET_KEY=<chuoi-bi-mat-toi-thieu-32-ky-tu>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
APP_TIMEZONE=Asia/Ho_Chi_Minh
SUPERSTORE_DATABASE_NAME=sales_management_superstore
```

> Không đưa file `.env` thật vào Git. Hệ thống tự động chặn Import Superstore nếu phát hiện máy chủ không phải PostgreSQL Local hoặc tên database không khớp `SUPERSTORE_DATABASE_NAME` (khi được cấu hình).

---

## 8. Quy trình khởi tạo & vận hành hệ thống (7 bước chuẩn)

Chạy toàn bộ các lệnh từ thư mục gốc dự án (không cần cấu hình `PYTHONPATH`):

1. **Tạo database PostgreSQL Local (UTF-8)** — ví dụ `sales_management_superstore` (chỉ làm 1 lần):
   ```bash
   createdb -U <user> -E UTF8 sales_management_superstore
   # Hoặc nếu dùng Docker PostgreSQL:
   # docker exec ie221-postgres psql -U <user> -d postgres -c \
   #   "CREATE DATABASE sales_management_superstore WITH ENCODING 'UTF8' TEMPLATE template0;"
   ```
2. **Tạo đủ 10 bảng** (có thể dùng lệnh chuẩn `python -m app.database` hoặc gộp trong bước 3):
   ```bash
   python -m app.database
   ```
3. **Khởi tạo 10 bảng + duy nhất 1 tài khoản Admin tối thiểu** (`NV001` / `TK001` / `admin_01` / `Admin@123`, chạy lại an toàn, không xóa dữ liệu cũ):
   ```bash
   python -m scripts.init_superstore_db
   ```
4. **Khởi chạy máy chủ FastAPI duy nhất tại cổng `8000`**:
   ```bash
   ./scripts/run.sh
   # hoặc trên macOS/Linux/Windows:
   python -m scripts.run
   # hoặc trực tiếp:
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
5. **Truy cập ứng dụng**:
   - Giao diện web **Mây POS**: http://127.0.0.1:8000/
   - Tài liệu API **Swagger UI**: http://127.0.0.1:8000/docs
   - **Health Check**: `GET http://127.0.0.1:8000/api/health`
6. **Đăng nhập Admin (`admin_01` / `Admin@123`)** → vào mục **Import Superstore** → chọn file `data/Dataset_Superstore.xlsx` → bấm **Xem trước dữ liệu** → bấm **Xác nhận nhập dữ liệu**.
7. **Sử dụng toàn bộ hệ thống**: xem Tổng quan (mặc định *Tất cả thời gian*), bán hàng tại quầy POS (`F3` tìm sản phẩm, `F4` tìm khách hàng, để trống chọn Khách lẻ), nhập kho thủ công, kiểm kê, hủy đơn mới và xuất báo cáo Excel.

### Nâng cấp cấu trúc CSDL có sẵn (không mất dữ liệu)

```bash
# Xem trước DDL PostgreSQL (không kết nối CSDL)
python -m scripts.migrate --print-sql

# Nâng cấp cấu trúc an toàn (giữ nguyên toàn bộ dữ liệu lịch sử)
python -m scripts.migrate
```

---

## 9. Kiểm thử nhanh

```bash
# Thu thập toàn bộ test case
python -m pytest --collect-only -q

# Chạy trên SQLite độc lập
python -m pytest -v

# Chạy đầy đủ 100% test trên PostgreSQL Local độc lập (dùng schema tạm, không chạm dữ liệu thật)
TEST_PG_URL="postgresql+psycopg://<user>:<pass>@127.0.0.1:5432/<test_db>" python -m pytest -v
```

---

## 10. Tài liệu liên quan

- [Tài liệu API chi tiết (55 endpoint / 12 nhóm)](docs/API.md)
- [Hướng dẫn Import Dataset Superstore & Khởi tạo hệ thống](docs/SUPERSTORE_IMPORT.md)
- [Hướng dẫn kiểm thử Pytest, đồng thời PostgreSQL & Postman](docs/TESTING.md)
- Bộ Postman Collection tổng hợp (55/55 API): `postman/Sales_Management_API.postman_collection.json`
- Báo cáo chuyển đổi hệ thống 55 API: [BAO_CAO_CHUYEN_DOI_55_API.md](BAO_CAO_CHUYEN_DOI_55_API.md)

Giao diện Mây POS sử dụng bộ biểu tượng Lucide đóng gói tại `frontend/icons.svg` (xem `frontend/LUCIDE-LICENSE.txt`).


### Chọn kịch bản Postman

- **Đã nhập Superstore** — dùng Folder 16 trên bản demo. Kịch bản tạo và hủy đơn, đồng thời làm tăng tồn ròng 4 đơn vị ở sản phẩm được chọn.
- **Kiểm thử đủ 90 request** — chỉ chạy trên database thử nghiệm mới có Admin tối thiểu. Dùng thứ tự có sẵn trong collection theo [hướng dẫn kiểm thử](docs/TESTING.md#34-chạy-toàn-bộ-collection).
- `scripts/seed_superstore.py` chỉ nạp 8 bảng thử nghiệm. Để có lịch sử nhập và tồn đầu, hãy dùng giao diện Import hoặc Folder 15 sau khi khởi tạo Admin.
