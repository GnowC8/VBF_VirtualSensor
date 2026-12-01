# Package `bowlfeeder`

`bowlfeeder` là package Python chính của hệ thống cảm biến ảo cho phễu rung.
Package này chứa toàn bộ code runtime được cài đặt bởi `pip`; dữ liệu nghiên cứu,
cấu hình, kiểm thử và tài liệu được đặt ngoài package.

## Cấu trúc package

```text
bowlfeeder/
├── core/          Mô hình dữ liệu, sự kiện và interface dùng chung
├── acquisition/   Các nguồn cung cấp frame
├── vision/        Tiền xử lý, detection và tracking
├── sensing/       Quan sát passage/trap, correlation và phép chiếu kết quả
├── application/   Điều phối pipeline, cấu hình runtime và ghi sự kiện
├── main.py        CLI và composition root
├── __main__.py    Cho phép chạy `python -m bowlfeeder`
├── __init__.py    Khai báo regular Python package, không khởi động runtime
└── py.typed       Khai báo package cung cấp type hints
```

### `core`

Phần ổn định nhất của hệ thống. Nó định nghĩa các giá trị bất biến như frame,
timestamp, bounding box, detection, track, passage event và trap event; đồng thời
định nghĩa các `Protocol` mà nguồn ảnh và từng bước xử lý phải tuân theo.

`core` chỉ dùng Python standard library. Nó không biết MindVision, OpenCV, YOLO,
GUI hoặc cách lưu file cụ thể.

### `acquisition`

Chuyển một nguồn ảnh cụ thể thành `FrameRead` và `FramePacket` chuẩn. Hiện tại chỉ
có `SyntheticSource` để kiểm tra kiến trúc. Adapter MindVision, video offline và
recorded-frame chưa được triển khai.

### `vision`

Nhận frame phân tích và tạo detection rồi tracking timeline. Hiện `smoke.py` chỉ
có preprocessor giữ nguyên ảnh, detector rỗng và tracker rỗng. Chúng xác nhận
pipeline có thể chạy, không phải thuật toán thị giác máy tính.

### `sensing`

Biến tracking timeline thành thông tin cảm biến ảo. Hai observer passage và trap
được thiết kế độc lập nhưng nhận cùng một `TrackingStep` bất biến. `VirtualSensor`
chỉ đếm passage event đã được xác nhận và chống áp dụng lại cùng một event ID.

Phase 1 chưa có thuật toán xác nhận passage, đánh giá trap hoặc correlation thực.

### `application`

Điều phối một lần chạy thông qua các interface trong `core`:

```text
FrameSource -> Preprocessor -> Detector -> Tracker
                                      |-> TrapObserver
                                      |-> PassageObserver
                                             |
                                      EventCorrelator
                                             |
                                      VirtualSensor
                                             |
                                         EventSink
```

`pipeline.py` quản lý thứ tự xử lý và vòng đời nguồn. `runtime.py` đọc YAML nghiêm
ngặt. `recorder.py` ghi log JSON có cấu trúc. `application` không tự chọn camera,
model hoặc thuật toán cụ thể.

### `main.py`

Đây là composition root duy nhất: đọc tham số CLI, nạp cấu hình, tạo implementation
cụ thể và truyền chúng vào `Pipeline`. Việc chọn MindVision, video, YOLO hoặc
tracker sau này phải nằm ở ranh giới composition này hoặc factory do nó gọi.

## Trạng thái hiện tại

Đã có:

- Hợp đồng frame, thời gian, geometry, detection, track và event.
- Pipeline đồng bộ, single-run, đóng nguồn kể cả khi lỗi.
- Nguồn synthetic và cấu hình YAML mẫu.
- Event identity, chống đếm lặp và tổng OK/NG/Unknown.
- CLI, structured logging và kiểm tra dependency boundary.

Chưa có:

- Adapter camera MindVision dùng `mvsdk`.
- Nguồn video offline và timestamp PTS.
- Preprocessing, detector và tracker thực.
- Passage/trap policy và event correlation thực.
- GUI, lưu artifact thí nghiệm và đánh giá độ chính xác.

Chạy bản smoke hiện tại:

```powershell
.venv\Scripts\python.exe -m bowlfeeder run --config configs/synthetic.yaml
```

Tài liệu review đầy đủ nằm tại
[`docs/architecture/system_architecture_review.md`](../../docs/architecture/system_architecture_review.md).

