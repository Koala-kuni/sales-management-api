# TV2 · 2.2 Sản phẩm và 2.3 Tồn kho

## Chạy thử

Kích hoạt môi trường Python 3.12 của dự án rồi chạy từ thư mục sales-management-api.

```bash
python -B -m pytest -p no:cacheprovider -q tests
python -B tests/demo_21.py
```

Mở [Swagger](http://127.0.0.1:8121/docs) hoặc nhập bộ [Postman 2.2–2.3](../postman/TV2_2_2_2_3.postman_collection.json) và chạy theo thứ tự bằng Collection Runner. Hai yêu cầu đầu đăng nhập và lưu token cho phiên chạy. Khởi động lại máy chủ trước khi chạy lại bộ yêu cầu để xóa dữ liệu thử.

Demo dùng SQLite trong RAM và chạy ứng dụng đã tích hợp. Cấu hình demo thay thế kết nối Neon trong tiến trình thử. SQLite không mô phỏng khóa dòng đồng thời của PostgreSQL.

## Quyền và ví dụ

| API | Quyền | Ví dụ |
|---|---|---|
| GET /api/products | Admin, Staff | ?tu_khoa=gỗ&ma_loai_sp=REF21&dang_kinh_doanh=true |
| GET /api/products/{ma_sp} | Admin, Staff | /api/products/A |
| POST /api/products | Admin | Dữ liệu mẫu bên dưới |
| PUT /api/products/{ma_sp} | Admin | `{"don_gia":55000}` hoặc `{"dang_kinh_doanh":false}` |
| POST /api/products/{ma_sp}/restock | Admin | `{"so_luong":4}` |
| GET /api/reports/low-stock | Admin | ?nguong=5 |

```json
{
  "ma_sp": "A",
  "ten_sp": "Bàn gỗ",
  "ma_loai_sp": "REF21",
  "ma_ncc": "REF21",
  "don_gia": 50000,
  "ton_kho": 5
}
```

Giá bán là số nguyên VNĐ dương. Tồn đầu kỳ mặc định 0. PUT chỉ thay đổi các trường gửi lên, giữ nguyên mã và tồn kho. Ngừng bán giữ lại sản phẩm, chi tiết đơn và giá lúc bán. Có thể mở bán lại bằng cách gửi `{"dang_kinh_doanh":true}`.

Nhập kho cộng thêm số nguyên dương. Báo cáo lấy cả sản phẩm đã ngừng bán, xếp tăng dần theo số tồn rồi mã. Hai danh sách hỗ trợ `bo_qua` và `gioi_han` (mặc định 50, tối đa 100). Ở ngưỡng 5 trong bộ thử, kết quả gồm SP21 (0), C (4), A (5). B đã nhập thêm 4 từ mức 2 lên 6 nên nằm ngoài danh sách.

HTTP 401 khi chưa đăng nhập, 403 khi thiếu quyền, 404 khi không tìm thấy mã, 409 khi trùng mã hoặc xung đột lúc lưu và 422 khi dữ liệu sai.

## Cấu trúc và tích hợp

Router kiểm tra quyền và chuyển yêu cầu đến DichVuSanPham. Schema kiểm tra dữ liệu. DichVuSanPham kế thừa DichVuCoSo, ghi đè lay_danh_sach và lay_theo_ma, dùng chung giao dịch của lớp cha. Nhập kho dùng SELECT FOR UPDATE trước khi cộng số lượng.

## Kiểm tra tên loại sản phẩm trong mục 2.1

Chạy [bộ Postman 2.1](../postman/TV2_2_1.postman_collection.json) trên máy chủ demo vừa khởi động. Khi dùng PostgreSQL, chỉ mục duy nhất của bảng loai_sp dùng lower() để so sánh tên. Kiểm tra khả năng chuyển chữ hoa tiếng Việt của CSDL bằng truy vấn chỉ đọc sau.

```sql
SELECT lower('NỘI thất') = lower('Nội thất') AS nhan_dien_trung_ten;
```

Trên PostgreSQL cục bộ, en_US.UTF-8 trả true và API từ chối tên trùng với HTTP 409. Locale C trả false và có thể cho phép cả hai tên. Kiểm tra cấu hình trước khi dùng dữ liệu thật. Thử nghiệm cục bộ không xác nhận cấu hình trên Neon.
