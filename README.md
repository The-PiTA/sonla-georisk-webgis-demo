# GeoRisk Sơn La

> WebGIS dự báo nguy cơ sạt lở theo vùng quan tâm, đưa kết quả mô hình trở lại đúng vị trí cần quan sát trên bản đồ.

<p align="center">
  <img src="docs/images/webgis-toan-tinh-son-la.jpg" alt="Giao diện WebGIS GeoRisk Sơn La quan sát khu vực miền núi Sơn La" width="100%" />
</p>

## Bài toán

Ở khu vực miền núi, nguy cơ sạt lở không được quan sát trên một vị trí cố định. Người dùng cần xác định một vùng quan tâm, xem các yếu tố địa hình - môi trường tại vùng đó và nhận kết quả đủ trực quan để tiếp tục kiểm tra thực địa hoặc lập kế hoạch theo dõi.

GeoRisk Sơn La xây dựng luồng làm việc này trên WebGIS: chọn vùng trên bản đồ, gọi mô hình dự báo không gian theo từng pixel, phân lớp mức nguy cơ và hiển thị lại overlay cùng vùng cảnh báo. Kết quả được gắn với tọa độ, thay vì tồn tại như một bảng số liệu hoặc bản đồ nguy cơ tĩnh.

## Trải nghiệm sản phẩm

<p align="center">
  <img src="docs/images/webgis-ket-qua-aoi.jpg" alt="Kết quả dự báo nguy cơ sạt lở cho vùng quan tâm trên GeoRisk Sơn La" width="49%" />
  <img src="docs/images/webgis-kiem-tra-diem.jpg" alt="Kiểm tra xác suất nguy cơ tại một điểm trên GeoRisk Sơn La" width="49%" />
</p>

| Thao tác | Giá trị nhận được |
| --- | --- |
| Chọn AOI mẫu hoặc vẽ vùng quan tâm | Khoanh đúng khu vực cần phân tích trên bản đồ |
| Chạy dự báo | Sinh overlay xác suất, lớp phân vùng nguy cơ và tóm tắt kết quả cho AOI |
| Kiểm tra một điểm | Xem xác suất dự báo cùng các yếu tố đầu vào tại vị trí được chọn |
| Xuất kết quả | Tải GeoJSON vùng cảnh báo và JSON tóm tắt để tiếp tục tích hợp GIS |

## Quy trình dự báo không gian

```text
AOI mẫu hoặc vùng người dùng vẽ
            ↓
Chuẩn hóa ranh giới từ WGS84 sang hệ tọa độ của raster
            ↓
Đọc và căn chỉnh 15 lớp raster yếu tố trong factor pack
            ↓
Tạo đặc trưng theo ngữ cảnh lân cận cho từng pixel
            ↓
GeoRisk Demo Bundle dự báo xác suất sạt lở
            ↓
Phân lớp nguy cơ, tạo polygon vùng cảnh báo
            ↓
PNG overlay + GeoJSON + JSON tóm tắt → MapLibre WebGIS
```

FastAPI đảm nhiệm luồng suy luận và tạo đầu ra bản đồ. MapLibre hiển thị lớp kết quả, hỗ trợ thao tác AOI và cho phép kiểm tra chi tiết theo điểm.

## Thành phần kỹ thuật

| Thành phần | Vai trò |
| --- | --- |
| MapLibre WebGIS | Hiển thị nền bản đồ, AOI, overlay dự báo và vùng cảnh báo |
| FastAPI | Cung cấp API suy luận, kiểm tra điểm và xuất kết quả |
| Raster factor pack | Đại diện các yếu tố không gian đầu vào trong phạm vi dữ liệu mẫu |
| GeoRisk Demo Bundle | Sinh xác suất nguy cơ cho từng pixel trong vùng được chọn |
| GeoJSON và PNG overlay | Đóng gói kết quả để trực quan hóa và tích hợp tiếp trong GIS |

## Chạy ứng dụng

Yêu cầu: Python 3.11 hoặc mới hơn.

```powershell
cd Prj\sonla-georisk-webgis-demo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\run_local.ps1
```

Mở [http://127.0.0.1:8000](http://127.0.0.1:8000), chọn **Chạy AOI mẫu** hoặc vẽ một vùng trên bản đồ để thực hiện suy luận.

Kiểm tra API:

```powershell
python -m unittest discover -s tests -v
```

## Cấu trúc repository

```text
sonla-georisk-webgis-demo/
├── backend/app/       # FastAPI, chuẩn hóa AOI, đọc raster và suy luận
├── frontend/          # Giao diện MapLibre WebGIS
├── models/            # Model bundle phục vụ chạy demo
├── data_test/input/   # Factor pack và AOI mẫu có kích thước nhỏ
├── data_test/output/  # Đầu ra sinh khi chạy, không theo dõi bằng Git
├── docs/              # Ảnh giao diện, pipeline và slide giới thiệu
└── tests/             # Kiểm thử smoke test cho API
```

## Dữ liệu và phạm vi sử dụng

- Repository chỉ phát hành `data_test/input/factor_pack`, là gói dữ liệu mẫu tối thiểu để tái hiện luồng suy luận.
- Dữ liệu nghiên cứu đầy đủ, dữ liệu kiểm kê sạt lở, số liệu đánh giá và đầu ra gốc không được công khai trong repository.
- Kết quả trên giao diện là đầu ra của pipeline với dữ liệu mẫu, phục vụ kiểm tra kỹ thuật và trải nghiệm WebGIS.
- Sản phẩm không thay thế cảnh báo thiên tai chính thức, khảo sát thực địa hoặc quy trình ra quyết định của cơ quan có thẩm quyền.

## Tài liệu liên quan

- [Pipeline suy luận WebGIS](docs/pipeline.md)
- [Slide giới thiệu dự án](docs/slides.html)

---

Phát triển bởi **PiTA Team** - Practical Intelligence for Tangible AI.
