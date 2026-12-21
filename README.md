# Sales Management API (IE221)

RESTful API quản lý bán hàng và tồn kho bằng Python, FastAPI, SQLAlchemy và PostgreSQL (Neon).

## 1. Yêu cầu môi trường
- Python 3.12
- Git

## 2. Cài đặt và chạy dự án
```powershell
# 1. Tải mã nguồn
git clone [https://github.com/Koala-kuni/sales-management-api.git](https://github.com/Koala-kuni/sales-management-api.git)
cd sales-management-api

# 2. Tạo và kích hoạt môi trường ảo
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Cài đặt thư viện
pip install -r requirements.txt

# 4. Tạo file biến môi trường
copy .env.example .env
```
Mở file `.env` vừa tạo và điền `DATABASE_URL` cùng `JWT_SECRET_KEY` (liên hệ TV1 để lấy chuỗi kết nối Neon).

## 3. Khởi chạy server
```powershell
uvicorn app.main:app --reload
```
- Mở Swagger UI tại: `http://127.0.0.1:8000/docs`
- Gọi thử `GET /api/health` → trả về `200` và `"database": "connected"` là thành công.

## 4. Quy ước làm việc nhóm
- Không push file `.env` và thư mục `.venv/` lên GitHub.
- Mỗi route nhận phiên CSDL từ `Depends(get_db)`.
- Lớp `services/` chủ động gọi `db.commit()` và `db.rollback()` (nhất là các nghiệp vụ tạo/hủy đơn cần giao dịch).
