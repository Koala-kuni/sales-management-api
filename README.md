# Hệ thống API Quản lý Bán hàng và Tồn kho (IE221)

RESTful Web API quản lý bán hàng, tồn kho, nhân sự và báo cáo doanh thu xây dựng bằng **Python 3.12**, **FastAPI**, **SQLAlchemy 2.x** và **PostgreSQL (Neon)** theo kiến trúc **MVC**, lập trình hướng đối tượng (**OOP**, kế thừa lớp trừu tượng `DichVuCoSo`), xác thực **JWT**, băm mật khẩu **Argon2** và phân quyền **RBAC (`ADMIN` / `STAFF`)**.

---

## 1. Cấu trúc thư mục (MVC)

```text
sales-management-api/
├── app/
│   ├── core/               # Cấu hình (.env), bảo mật JWT/Argon2, Custom Exception
│   ├── dependencies/       # Dependency xác thực JWT & phân quyền RBAC
│   ├── models/             # Lớp Model ORM ánh xạ 8 bảng PostgreSQL
│   ├── schemas/            # Lớp View (Pydantic) kiểm tra đầu vào & định dạng JSON
│   ├── services/           # Lớp nghiệp vụ OOP kế thừa DichVuCoSo (ABC)
│   ├── routers/            # Lớp Controller định nghĩa RESTful API endpoints
│   ├── database.py         # Kết nối PostgreSQL (Neon) & khởi tạo bảng
│   └── main.py             # Khởi chạy FastAPI & exception handler tập trung
├── docs/                   # Tài liệu mô tả chi tiết các phân hệ TV2
├── postman/                # Bộ kiểm thử Postman Collection (TV1, TV2, Reports)
├── tests/                  # Bộ kiểm thử tự động pytest (SQLite RAM / PostgreSQL)
├── seed.py                 # Script tạo dữ liệu mẫu tối thiểu (dự phòng)
├── seed_superstore.py      # Script nạp full dữ liệu Dataset_Superstore.xlsx (VNĐ)
├── requirements.txt        # Danh sách thư viện Python
└── .env.example            # Mẫu biến môi trường
```

---

## 2. Yêu cầu môi trường & Cài đặt

* **Python 3.12+**
* **Git**
* Cơ sở dữ liệu **PostgreSQL** (mặc định triển khai trên **Neon**)

### Trên Windows (PowerShell)

```powershell
# 1. Tải mã nguồn
git clone https://github.com/Koala-kuni/sales-management-api.git
cd sales-management-api

# 2. Tạo và kích hoạt môi trường ảo
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Cài đặt thư viện
pip install -r requirements.txt

# 4. Tạo file biến môi trường
copy .env.example .env
```

### Trên macOS / Linux (Bash / Zsh)

```bash
# 1. Tải mã nguồn
git clone https://github.com/Koala-kuni/sales-management-api.git
cd sales-management-api

# 2. Tạo và kích hoạt môi trường ảo
python3.12 -m venv .venv
source .venv/bin/activate

# 3. Cài đặt thư viện
pip install -r requirements.txt

# 4. Tạo file biến môi trường
cp .env.example .env
```

Mở file `.env` vừa tạo và điền đầy đủ thông tin:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>/<dbname>?sslmode=require
JWT_SECRET_KEY=<chuoi_bi_mat_ngau_nhien>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

---

## 3. Khởi tạo CSDL, Nạp dữ liệu & Chạy Server

### Khởi tạo 8 bảng trên PostgreSQL (Neon)

```bash
python -m app.database
```

### Nạp dữ liệu thực tế từ `Dataset_Superstore.xlsx` (Khuyên dùng)

Đặt file `Dataset_Superstore.xlsx` vào thư mục gốc dự án (hoặc truyền đường dẫn trực tiếp) rồi chạy:

```bash
python seed_superstore.py
# Hoặc truyền đường dẫn file:
# python seed_superstore.py /duong/dan/Dataset_Superstore.xlsx
```

Script tự động quy đổi doanh thu từ USD sang VNĐ (`× 26,000`), chuẩn hóa tên nhân viên có dấu tiếng Việt và nạp toàn bộ **17,695 bản ghi** vào 8 bảng:
* `nhan_vien`: 13 | `tai_khoan`: 12 | `khach_hang`: 793 | `loai_sp`: 17
* `nha_cung_cap`: 3 | `san_pham`: 1,862 | `don_hang`: 5,009 (`59,727,222,326` VNĐ) | `ctdh`: 9,986

*(Nếu không có file Excel, có thể chạy `python seed.py` để tạo nhanh dữ liệu tối thiểu cho tài khoản `admin_01`, `staff_01`.)*

### Khởi chạy máy chủ API

```bash
uvicorn app.main:app --reload
```

* **Swagger UI:** `http://127.0.0.1:8000/docs`
* **Kiểm tra kết nối:** `GET http://127.0.0.1:8000/api/health` → trả về `200 OK` và `"database": "connected"`.

---

## 4. Tài khoản Demo (sau khi chạy `seed_superstore.py`)

| Vai trò | Tên đăng nhập | Mật khẩu | Mã NV | Ghi chú |
| :--- | :--- | :--- | :--- | :--- |
| **`ADMIN`** | `admin_01` | `Admin@123` | `NV001` | Toàn quyền hệ thống & xem Báo cáo |
| **`STAFF`** | `staff_01` → `staff_11` | `Staff@123` | `NV002`–`NV012` | Lập đơn, xem đơn của mình, quản lý khách hàng |
| *(Chưa có TK)* | — | — | `NV013` | Dùng để kiểm thử `POST /api/auth/register` |

---

## 5. Danh sách tổng hợp RESTful API URL

### Hệ thống & Xác thực (`/api/health`, `/api/auth`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/health` | Công khai | Kiểm tra trạng thái API và kết nối PostgreSQL |
| `POST` | `/api/auth/login` | Công khai | Đăng nhập lấy JWT Access Token |
| `POST` | `/api/auth/register` | `ADMIN` | Cấp tài khoản đăng nhập mới cho nhân viên |
| `GET` | `/api/auth/me` | `ADMIN`, `STAFF` | Xem thông tin tài khoản hiện đang đăng nhập |

### Quản lý Nhân viên (`/api/employees`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/employees` | `ADMIN` | Tra cứu, lọc và phân trang danh sách nhân viên |
| `GET` | `/api/employees/{ma_nv}` | `ADMIN` | Xem chi tiết hồ sơ nhân viên theo mã |
| `POST` | `/api/employees` | `ADMIN` | Thêm mới nhân viên |
| `PUT` | `/api/employees/{ma_nv}` | `ADMIN` | Cập nhật thông tin hoặc trạng thái làm việc |
| `DELETE` | `/api/employees/{ma_nv}` | `ADMIN` | Cho nhân viên ngừng làm việc (xóa mềm) & khóa tài khoản liên kết |

### Quản lý Tài khoản (`/api/accounts`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/accounts` | `ADMIN` | Danh sách tài khoản (lọc vai trò, trạng thái, từ khóa) |
| `GET` | `/api/accounts/{ma_tk}` | `ADMIN` | Xem chi tiết tài khoản theo mã |
| `PATCH` | `/api/accounts/{ma_tk}/role` | `ADMIN` | Thay đổi vai trò (`ADMIN` / `STAFF`) |
| `PATCH` | `/api/accounts/{ma_tk}/status` | `ADMIN` | Khóa hoặc mở khóa tài khoản |
| `PATCH` | `/api/accounts/{ma_tk}/reset-password` | `ADMIN` | Đặt lại mật khẩu mới (băm Argon2) |

### Quản lý Khách hàng (`/api/customers`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/customers` | `ADMIN`, `STAFF` | Tra cứu và tìm kiếm khách hàng |
| `GET` | `/api/customers/{ma_kh}` | `ADMIN`, `STAFF` | Xem chi tiết khách hàng theo mã |
| `POST` | `/api/customers` | `ADMIN`, `STAFF` | Thêm mới khách hàng |
| `PUT` | `/api/customers/{ma_kh}` | `ADMIN`, `STAFF` | Cập nhật thông tin khách hàng |
| `DELETE` | `/api/customers/{ma_kh}` | `ADMIN` | Xóa khách hàng (chặn `409` nếu đã có đơn hàng) |

### Quản lý Loại sản phẩm & Nhà cung cấp (`/api/categories`, `/api/suppliers`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/categories` | `ADMIN`, `STAFF` | Tra cứu danh sách loại sản phẩm |
| `GET` | `/api/categories/{ma_loai_sp}` | `ADMIN`, `STAFF` | Xem chi tiết loại sản phẩm |
| `POST` | `/api/categories` | `ADMIN` | Thêm mới loại sản phẩm (chống trùng tên chuẩn hóa) |
| `PUT` | `/api/categories/{ma_loai_sp}` | `ADMIN` | Cập nhật thông tin loại sản phẩm |
| `DELETE` | `/api/categories/{ma_loai_sp}` | `ADMIN` | Xóa loại sản phẩm chưa có sản phẩm liên kết |
| `GET` | `/api/suppliers` | `ADMIN`, `STAFF` | Tra cứu danh sách nhà cung cấp |
| `GET` | `/api/suppliers/{ma_ncc}` | `ADMIN`, `STAFF` | Xem chi tiết nhà cung cấp |
| `POST` | `/api/suppliers` | `ADMIN` | Thêm mới nhà cung cấp |
| `PUT` | `/api/suppliers/{ma_ncc}` | `ADMIN` | Cập nhật nhà cung cấp / trạng thái hợp tác |
| `DELETE` | `/api/suppliers/{ma_ncc}` | `ADMIN` | Xóa nhà cung cấp chưa có sản phẩm liên kết |

### Quản lý Sản phẩm & Tồn kho (`/api/products`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/products` | `ADMIN`, `STAFF` | Tra cứu sản phẩm (lọc từ khóa, loại SP, trạng thái kinh doanh) |
| `GET` | `/api/products/{ma_sp}` | `ADMIN`, `STAFF` | Xem chi tiết sản phẩm, giá bán và tồn kho |
| `POST` | `/api/products` | `ADMIN` | Thêm mới sản phẩm (giá nguyên VNĐ dương) |
| `PUT` | `/api/products/{ma_sp}` | `ADMIN` | Cập nhật giá/thông tin hoặc ngừng kinh doanh mềm |
| `POST` | `/api/products/{ma_sp}/restock` | `ADMIN` | Nhập thêm hàng vào kho (khóa dòng `SELECT FOR UPDATE`) |

### Quản lý Đơn hàng (`/api/orders`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `POST` | `/api/orders` | `ADMIN`, `STAFF` | Lập đơn bán hàng (gộp dòng trùng mã, chốt giá bán, trừ tồn trong 1 transaction) |
| `GET` | `/api/orders` | `ADMIN`, `STAFF` | Xem danh sách đơn (Admin xem tất cả, Staff chỉ xem đơn của mình) |
| `GET` | `/api/orders/{ma_dh}` | `ADMIN`, `STAFF` | Xem chi tiết đơn hàng kèm các dòng `ctdh` |
| `PUT` | `/api/orders/{ma_dh}/cancel` | `ADMIN` | Hủy đơn sang `CANCELLED` và hoàn kho an toàn (chống hủy lặp) |

### Báo cáo & Thống kê (`/api/reports`)

| Method | URL | Quyền | Mô tả |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/reports/revenue` | `ADMIN` | Tổng doanh thu (`COMPLETED`), số đơn hoàn thành/hủy và chuỗi doanh thu theo `day` / `month` / `year` |
| `GET` | `/api/reports/employees` | `ADMIN` | Bảng xếp hạng hiệu suất bán hàng của toàn bộ nhân viên |
| `GET` | `/api/reports/top-products` | `ADMIN` | Top sản phẩm bán chạy theo `doanh_thu` hoặc `so_luong` |
| `GET` | `/api/reports/categories` | `ADMIN` | Cơ cấu số đơn, sản lượng và doanh thu theo loại sản phẩm |
| `GET` | `/api/reports/low-stock` | `ADMIN` | Cảnh báo sản phẩm có tồn kho nhỏ hơn hoặc bằng `nguong` |

---

## 6. Kiểm thử (Pytest & Postman)

### Chạy kiểm thử tự động bằng `pytest`

Bộ test mặc định chạy trên SQLite trong RAM nên hoàn toàn độc lập, không ảnh hưởng dữ liệu thật trên Neon:

```bash
python -B -m pytest -p no:cacheprovider -v tests
```

*(Tùy chọn kiểm thử khóa dòng đồng thời trên PostgreSQL cục bộ: đặt biến `TV2_TEST_PG_SOCKET` theo hướng dẫn trong `docs/README_2_4_2_5.md`.)*

### Kiểm thử bằng Postman

Import các file trong thư mục `postman/` vào Postman và chạy bằng **Collection Runner**:

* `postman/TV1_Reports.postman_collection.json`: Kiểm thử toàn bộ phân hệ TV1 (`health`, `auth`, `employees`, `accounts`, `customers`) và 5 API `/api/reports/*` trực tiếp trên server thật (`uvicorn app.main:app --reload`, cổng `8000`).
* `postman/TV2_2_1.postman_collection.json`, `TV2_2_2_2_3.postman_collection.json`, `TV2_2_4_2_5.postman_collection.json`: Kiểm thử chi tiết các phân hệ TV2 trên máy chủ demo cục bộ (`python -B tests/demo_21.py`, cổng `8121`).

---

## 7. Quy ước nhóm & Git

* Không đẩy `.env`, `.venv/`, `.DS_Store`, `__pycache__/` lên GitHub (đã khai báo trong `.gitignore`).
* Mỗi route nhận phiên CSDL qua `Depends(get_db)`; các lớp `DichVu*` kế thừa `DichVuCoSo` và chủ động quản lý `commit`/`rollback`.
