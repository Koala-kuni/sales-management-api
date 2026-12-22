# TV2 · Tạo, xem và hủy đơn hàng

## Chạy thử từ thư mục sales-management-api sau khi kích hoạt môi trường Python

```bash
python -B -m pytest -p no:cacheprovider -q tests
python -B tests/demo_21.py
```

Mở [Swagger](http://127.0.0.1:8121/docs) hoặc chạy [34 yêu cầu Postman](../postman/TV2_2_4_2_5.postman_collection.json) theo thứ tự bằng Collection Runner. Khởi động lại máy chủ trước mỗi lượt để tránh trùng mã với dữ liệu cũ. Bản demo dùng SQLite trong RAM và các module của dự án hiện tại. Ba tài khoản thử là admin_demo, staff_demo và staff2_demo, cùng mật khẩu Demo21@local.

| API | Staff | Admin |
|---|---|---|
| POST /api/orders | Lập đơn của mình | Lập đơn của mình |
| GET /api/orders | Chỉ đơn mình lập | Tất cả đơn |
| GET /api/orders/{ma_dh} | Chỉ đơn mình lập | Mọi đơn |
| PUT /api/orders/{ma_dh}/cancel | 403 | Hủy và hoàn kho |

Danh sách lọc theo quyền trước khi phân trang bằng `bo_qua` và `gioi_han`. Chi tiết đơn ngoài phạm vi xem trả 404. Quyền này giữ nguyên sau khi hủy. Thiếu thông tin đăng nhập trả 401.

## 2.4 · Lập đơn

```json
{
  "ma_dh": "DH01",
  "chi_tiet": [
    {"ma_sp": "A", "so_luong": 1},
    {"ma_sp": "B", "so_luong": 1},
    {"ma_sp": "A", "so_luong": 1}
  ]
}
```

Có thể bỏ mã đơn để hệ thống tự sinh. Bỏ `ma_kh` khi bán lẻ, hoặc gửi mã khách đã tồn tại. Không gửi mã nhân viên, giá bán, trạng thái hay tổng tiền. Số lượng phải là số nguyên dương. Sai cấu trúc trả 422.

Dịch vụ lấy nhân viên từ tài khoản hiện tại, gộp số lượng theo mã, khóa các sản phẩm theo thứ tự mã rồi đọc giá và tồn kho. Không tìm thấy khách hoặc sản phẩm trả 404. Thiếu hàng, ngừng bán hoặc trùng mã đơn trả 409. Khi lỗi, giao dịch hoàn tác cả đơn, chi tiết và thay đổi kho.

Với giá A là 50.000 VNĐ và B là 30.000 VNĐ, đơn trả 201, tổng 130.000 VNĐ. Tồn A từ 5 xuống 3, B từ 2 xuống 1. Đổi giá A sau đó không làm thay đổi giá đã lưu trong chi tiết đơn.

## 2.5 · Hủy đơn

Gửi PUT /api/orders/DH01/cancel bằng tài khoản Admin, không cần nội dung yêu cầu. Dịch vụ khóa đơn, kiểm tra COMPLETED, khóa sản phẩm theo thứ tự mã rồi hoàn số lượng đã bán. Cùng giao dịch đó ghi CANCELLED và ngay_huy. Hủy thành công trả 200. Hủy lại trả 409, số tồn giữ nguyên.

TV1 có thể tính doanh thu bằng tổng `don_hang.thanh_tien` của các đơn COMPLETED, nhóm theo `ma_nv` và lọc theo `ngay_dh`. Đơn đã hủy vẫn lưu số tiền gốc. Trong bộ Postman, sau khi hủy DH01 còn DH02 của NVSTAFF2 trị giá 90.000 VNĐ.

## Kiểm tra giao dịch đồng thời

SQLite bỏ qua bài thử đồng thời. Để chạy riêng trên PostgreSQL thử nghiệm cục bộ, đặt TV2_TEST_PG_SOCKET bằng đường dẫn thư mục socket Unix của máy chủ đang chạy, dùng CSDL postgres và vai trò tv2 có quyền tạo schema. Mỗi bài thử tạo một schema tên ngẫu nhiên rồi xóa chính schema đó khi kết thúc. Không dùng CSDL thật.

```bash
TV2_TEST_PG_SOCKET=/duong/dan/socket python -B -m pytest -p no:cacheprovider -q tests/test_24_25.py
```

Hai người cùng mua C khi chỉ còn một chiếc phải nhận 201 và 409, tồn còn 0. Hai yêu cầu hủy cùng đơn phải nhận 200 và 409, tồn trở lại 1.
