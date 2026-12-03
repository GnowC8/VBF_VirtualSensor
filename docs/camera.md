# Đọc frame từ camera MindVision

## Live development (verified 2026-12-03)

From `D:/masters_thesis/bowl_feeder_vision_sensor`, use the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -m bowlfeeder ui --port 8000 --reload
```

Stable acquisition mode uses the same command without `--reload`.
Both modes serve `http://127.0.0.1:8000`; no extra frontend server is required.

Development retains vanilla HTML/CSS/JavaScript and FastAPI/Uvicorn. CSS is replaced
in place. Static images are cache-busted. HTML/JavaScript changes reload the page,
retain the selected route, preserve available form values and dataset drafts in
session storage, and attach to the existing backend run. File-picker selections
cannot be restored by browsers; backend-only in-memory source sessions cannot
survive a backend restart. This is Live Reload, not JavaScript module HMR.

The WebSocket watcher checks only static resources and `configs`, hashes content,
and waits for two stable polls. Invalid JSON/YAML waits for a valid document.
Configuration events include the changed path and can be consumed through
`development:data-changed`; an active run's frozen configuration is never mutated.
Only an unchanged default YAML editor is automatically refreshed. Other config
consumers need an explicit handler. No runtime data directories are watched.

Python changes are syntax-checked and debounced by the development supervisor.
On Windows, a token-protected local shutdown request stops and joins acquisition
workers before Uvicorn exits; the supervisor starts a replacement only after the
old process exits. WebSocket loops receive a stopping flag and send heartbeats so
closed browser connections cannot leave shutdown waiting indefinitely. A failed
clean shutdown cancels restart instead of opening another camera owner.
The frontend reconnects to the development channel and reports the lost run;
camera acquisition must be resumed explicitly. No automatic camera reopen occurs.

Verified: CSS changes preserved backend/run identity and advancing camera frames;
HTML menu changes automatically appeared and retained the same camera run;
YAML changes emitted targeted notifications; Python edits changed backend boot
identity and ended the old run. The camera then reopened and returned three real
1600x1200 frames without timeouts. Logo replacement and Device layout are pending
the Phase 01 shell and official branding asset.

## Live development (verified 2026-12-03)

From `D:/masters_thesis/bowl_feeder_vision_sensor`, use the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -m bowlfeeder ui --port 8000 --reload
```

Stable acquisition mode uses the same command without `--reload`.
Both modes serve `http://127.0.0.1:8000`; no extra frontend server is required.

Development retains vanilla HTML/CSS/JavaScript and FastAPI/Uvicorn. CSS is replaced
in place. Static images are cache-busted. HTML/JavaScript changes reload the page,
retain the selected route, preserve available form values and dataset drafts in
session storage, and attach to the existing backend run. File-picker selections
cannot be restored by browsers; backend-only in-memory source sessions cannot
survive a backend restart. This is Live Reload, not JavaScript module HMR.

The WebSocket watcher checks only static resources and `configs`, hashes content,
and waits for two stable polls. Invalid JSON/YAML waits for a valid document.
Configuration events include the changed path and can be consumed through
`development:data-changed`; an active run's frozen configuration is never mutated.
Only an unchanged default YAML editor is automatically refreshed. Other config
consumers need an explicit handler. No runtime data directories are watched.

Python changes are syntax-checked and debounced by the development supervisor.
On Windows, a token-protected local shutdown request stops and joins acquisition
workers before Uvicorn exits; the supervisor starts a replacement only after the
old process exits. WebSocket loops receive a stopping flag and send heartbeats so
closed browser connections cannot leave shutdown waiting indefinitely. A failed
clean shutdown cancels restart instead of opening another camera owner.
The frontend reconnects to the development channel and reports the lost run;
camera acquisition must be resumed explicitly. No automatic camera reopen occurs.

Verified: CSS changes preserved backend/run identity and advancing camera frames;
HTML menu changes automatically appeared and retained the same camera run;
YAML changes emitted targeted notifications; Python edits changed backend boot
identity and ended the old run. The camera then reopened and returned three real
1600x1200 frames without timeouts. Logo replacement and Device layout are pending
the Phase 01 shell and official branding asset.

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

Mặc định binding nằm tại `sdk/mindvision/Python/mvsdk.py` trong source repository,
được xác định từ vị trí module, không phụ thuộc thư mục chạy. SDK được chuyển
nguyên trạng từ thư mục vệ tinh vào đây theo phê duyệt ngày 2026-12-03.
Có thể dùng SDK khác bằng đường dẫn rõ ràng:

```powershell
.venv/Scripts/python.exe -B -m bowlfeeder camera --sdk-path D:/masters_thesis/bowl_feeder_vision_sensor/sdk/mindvision/Python/mvsdk.py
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

## Giao diện Online / Offline (2026-12-03)
- Mở http://127.0.0.1:8000/#camera. Online: Tìm camera / Ping, chọn camera có kết nối, Kết nối; Ngắt kết nối để trả camera. Camera mạng phải phản hồi ICMP trước khi mở. USB dùng SDK discovery vì không có IP. Ping thành công chưa bảo đảm SDK mở được (ví dụ camera bị ứng dụng khác giữ).
- Frame qua Pipeline duy nhất và WebSocket, buffer giới hạn trong RAM. FPS giao diện là tốc độ nhận preview, không phải FPS cảm biến hay kết quả đo mất frame. Không tự ghi ảnh/video hoặc file cấu hình tạm.
- Phơi sáng được áp dụng khi mở camera; bỏ trống giữ thiết lập hiện có. Offline dùng video/ảnh và luồng dữ liệu hiện có; dừng camera trước khi đổi nguồn.
- Kiểm chứng hardware ngày 2026-12-03: camera Z J-S300C-T, IP 169.254.33.246; 3 frame CLI 1600x1200 BGR8 không timeout; giao diện đã hiển thị frame thật với sequence tăng và FPS preview khoảng 33 tại thời điểm quan sát. Đây không phải kiểm chứng độ chính xác đếm.

