# Đọc frame từ camera MindVision

File đọc camera: `src/bowlfeeder/acquisition/mindvision.py`.
`MindVisionSource.open/read/close` dùng SDK chính hãng `mvsdk`.
OpenCV chỉ hiển thị ảnh trong `application/camera_preview.py`.
Lệnh camera không chạy detector, tracker hay logic đếm.

Chạy từ thư mục gốc project với `.venv` hiện có:

```powershell
# Liệt kê camera, không mở camera
.venv/Scripts/python.exe -m bowlfeeder camera --list

# Đọc và hiển thị liên tục; Q, Esc hoặc đóng cửa sổ để thoát
.venv/Scripts/python.exe -m bowlfeeder camera

# Kiểm tra lấy 10 frame mà không mở cửa sổ
.venv/Scripts/python.exe -m bowlfeeder camera --headless --frames 10

# Chọn camera và đặt phơi sáng thủ công 10 ms (đơn vị microsecond)
.venv/Scripts/python.exe -m bowlfeeder camera --camera-index 0 --exposure-us 10000
```

Mặc định binding nằm tại `../mindvision/Python/mvsdk.py`, tính từ thư mục chạy
lệnh. Chạy ở vị trí khác hoặc dùng SDK khác thì truyền đường dẫn rõ ràng:

```powershell
.venv/Scripts/python.exe -m bowlfeeder camera --sdk-path D:/masters_thesis/mindvision/Python/mvsdk.py
```

DLL/driver MindVision cần được cài đúng kiến trúc Python. Máy hiện tại có
`C:/Windows/System32/MVCAMSDK_X64.dll`. Có thể chỉ định `--dll-dir` nếu cần.
Không sửa binding chính hãng hoặc thêm đường dẫn vào `sys.path`.
Nếu cài project trên máy mới: `python -m pip install -e ".[camera,dev]"` sau
khi tạo môi trường và cài driver MindVision. Không tạo lại `.venv` đang dùng.

Nguồn chạy continuous mode, chọn MONO8 với camera mono và BGR8 với camera màu.
Không truyền `--exposure-us` thì giữ thiết lập phơi sáng camera đang có.
Pixel được copy sang `bytes` thuộc ứng dụng; raw buffer SDK được trả trong
`finally`, kể cả khi xử lý ảnh lỗi. Đóng camera cũng giải phóng output buffer.
Windows được lật ảnh theo demo chính hãng để hiển thị đúng chiều.

Timestamp là thời gian nhận frame trên máy tính (`host_monotonic`), không phải
thời điểm phơi sáng. Sequence là số frame adapter đọc, không phải bộ đếm mất
frame của thiết bị. Timeout khác EOF; mặc định 5 timeout liên tiếp sẽ dừng.

Nếu báo `Camera has been opened by other programs`, đóng phần mềm MindVision
hoặc ứng dụng khác đang giữ camera rồi chạy lại. Lỗi SDK được in kèm mã lỗi.

## Kiểm tra ngày 2026-11-09

- SDK enumerate được camera `Z J-S300C-T`, cổng NET-1000M.
- Thử mở để đọc 10 frame bị SDK từ chối với mã 32774: camera đang được chương
  trình khác mở. Chưa xác nhận lấy frame hoặc hiển thị ảnh thật trên hardware.
- Mock tests kiểm tra sở hữu pixel, timeout, lỗi SDK và giải phóng tài nguyên;
  các test này không thay thế kiểm tra camera thật.
