# GeoRisk Sơn La — WebGIS Demo dự báo nguy cơ sạt lở

> Bản trình diễn kỹ thuật của **PiTA (Practical Intelligence for Tangible AI)** · Tác giả: **Nguyễn Hải Nam**

GeoRisk Sơn La đưa quy trình suy luận không gian vào một giao diện WebGIS: người xem chọn vùng quan tâm (AOI), hệ thống đọc các raster yếu tố mẫu, chạy model đóng gói theo từng pixel và phủ kết quả nguy cơ trở lại bản đồ.

## Highlight — kết quả dự báo AOI mẫu

[![Bản đồ xác suất nguy cơ sạt lở do model sinh từ factor pack mẫu](docs/images/du-bao-aoi-mau.png)](docs/images/du-bao-aoi-mau.png)

> **Bấm vào ảnh để xem kích thước đầy đủ.** Đây là raster xác suất được sinh thật từ endpoint `GET /api/demo/prediction` trong lần chạy AOI mẫu; các vùng màu nóng biểu diễn xác suất cao hơn. Ảnh chỉ phục vụ minh hoạ kỹ thuật, không phải cảnh báo vận hành.

<details>
<summary>Xem minh hoạ giao diện WebGIS</summary>

![Giao diện WebGIS](docs/webgis-preview.svg)

</details>

## Insight của bài toán

Một bản đồ nguy cơ chỉ hữu ích khi người dùng có thể chuyển từ “xem một lớp bản đồ” sang “đặt câu hỏi trên đúng khu vực cần quan sát”. Vì vậy, sản phẩm tập trung vào vòng lặp ngắn: **chọn AOI → suy luận → nhìn overlay và vùng cảnh báo → kiểm tra một điểm cụ thể**. Đây là cách biến mô hình không gian thành một công cụ có thể giải thích được trong thao tác GIS.

## Khả năng có thể thử ngay

- Bản đồ MapLibre toàn màn hình với nền vệ tinh, topo hoặc đường phố.
- Nút **Chạy AOI mẫu** thực sự gọi FastAPI và sinh raster overlay/GeoJSON mới.
- Vẽ AOI hoặc dự báo theo khung nhìn hiện tại.
- Bấm điểm trên bản đồ để xem xác suất và yếu tố đầu vào.
- Tải xuống GeoJSON vùng cảnh báo cùng tóm tắt JSON của lần chạy.

## Chạy local

Yêu cầu: Python 3.11 khuyến nghị.

```powershell
cd Prj\sonla-georisk-webgis-demo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\run_local.ps1
```

Mở [http://127.0.0.1:8000](http://127.0.0.1:8000), sau đó chọn **Chạy AOI mẫu**. Lần chạy đầu có thể mất thêm thời gian để nạp model và tạo tệp kết quả trong `data_test/output/`.

Để kiểm tra API tự động:

```powershell
python -m unittest discover -s tests -v
```

## Cấu trúc source

```text
sonla-georisk-webgis-demo/
├── backend/app/             # FastAPI, đọc raster và suy luận
├── frontend/                # MapLibre WebGIS
├── models/                  # Model bundle đóng gói phục vụ demo
├── data_test/input/         # Factor pack và AOI mẫu, kích thước nhỏ
├── data_test/output/        # Kết quả tạo khi chạy (được gitignore)
├── docs/                    # Pipeline và slide giới thiệu
└── tests/                   # Smoke test cho API
```

## Dữ liệu, model và trách nhiệm sử dụng

- `factor_pack` chỉ là dữ liệu mẫu tối thiểu để tái hiện pipeline; không phải dữ liệu nghiên cứu đầy đủ.
- Model bundle được giữ để chứng minh luồng suy luận end-to-end. Repository không công bố dữ liệu huấn luyện, inventory gốc, số liệu đánh giá hay các kết quả cũ.
- Điểm/lớp sạt lở lịch sử không được phát hành trong demo công khai.
- Kết quả trên giao diện là minh hoạ kỹ thuật, **không phải** cảnh báo thiên tai hay cơ sở ra quyết định thực địa.

Xem thêm [pipeline suy luận](docs/pipeline.md) và [slide giới thiệu](docs/slides.html).
