# Pipeline suy luận WebGIS

```text
AOI mẫu / AOI người dùng vẽ
          ↓
Chuẩn hoá ranh giới WGS84 → CRS raster
          ↓
Đọc và căn chỉnh 15 raster yếu tố trong factor pack mẫu
          ↓
Tạo feature theo ngữ cảnh lân cận
          ↓
GeoRisk Demo Bundle dự báo xác suất theo từng pixel
          ↓
Phân lớp nguy cơ + polygon vùng cảnh báo
          ↓
PNG overlay, GeoJSON và tóm tắt JSON → MapLibre WebGIS
```

## Phạm vi dữ liệu công khai

Repository chỉ có `data_test/input/factor_pack`: một gói raster nhỏ để kiểm tra luồng suy luận. Dữ liệu gốc, dữ liệu kiểm kê sạt lở, kết quả nghiên cứu đầy đủ và đầu ra sinh tự động không được đưa lên GitHub. Lớp điểm lịch sử vì vậy được giữ rỗng trong bản demo.

## Cách đọc bản đồ

- **Chạy AOI mẫu**: gọi API `/api/demo/prediction` và sinh kết quả mới trong `data_test/output/`.
- **Vẽ AOI**: chọn vùng trên bản đồ rồi gọi `/api/predict/bbox`.
- **Bấm một điểm**: API `/api/inspect/point` trả về xác suất và các yếu tố đầu vào tại vị trí đó.

Các giá trị trên giao diện là kết quả của lần chạy với dữ liệu mẫu, chỉ dùng để minh hoạ luồng kỹ thuật; không phải công bố hiệu năng hay cảnh báo vận hành.
