# Tài liệu thiết kế UI/UX — Virtual Sensor for Bowl Feeder Output Counting

## 1. Bối cảnh

Phần mềm phục vụ luận văn thạc sĩ về "cảm biến ảo" (virtual sensor) dùng computer
vision để đếm số lượng và nhận diện hướng (orientation) của linh kiện (ốc vít/bulong)
trên bàn rung cấp phôi (vibratory bowl feeder). Ứng dụng desktop viết bằng
Python + PySide6.

Phần cứng/cơ khí được giả định **cố định** (camera gắn cố định vị trí), vì vậy ROI
và line-cross sau khi cấu hình sẽ được **khóa cứng (fixed)**, không thay đổi tự động
giữa các lần chạy, chỉ đổi khi người dùng chủ động vào lại mục cấu hình.

---

## 2. Ba trục điều khiển độc lập

| Trục | Điều khiển bởi | Trạng thái |
|---|---|---|
| Kết nối camera | Nút Connect | Disconnected → Connected |
| Ghi hình (Record) | Nút Record | Recording ↔ Not recording (độc lập hoàn toàn, thread riêng) |
| Thuật toán đếm | Nút Run/Stop | Stopped ↔ Running |

Không có khái niệm "Pause" riêng — camera luôn hiển thị live liên tục kể từ khi
Connected thành công.

---

## 3. Luồng màn hình tổng thể

```
1. CONNECT CAMERA
   - Chọn/quét nguồn camera → bấm Connect
   - Đủ điều kiện → camera hiển thị LIVE liên tục lên khung hình
   - Từ đây video không bao giờ tắt cho tới khi Disconnect hoặc mất kết nối

2. CAMERA CONFIG (mở bất cứ lúc nào khi đã Connected VÀ thuật toán đang Stop)
   - Chỉnh exposure, màu sắc, xoay video
   - Preview cập nhật real-time ngay khi chỉnh (KHÔNG record)
   - Bấm "Lưu config" → chốt thông số thu hình

3. OBJECT COUNTING CONFIG — vẽ ROI (mở bất cứ lúc nào khi đã Connected VÀ
   thuật toán đang Stop; lần đầu bắt buộc trước khi Run được)
   - Mở dưới dạng DIALOG/OVERLAY che lên khung video hiện tại (phương án 2a)
   - Vẽ ROI bằng chuột (kéo tạo hình chữ nhật/polygon)
   - Vẽ line-cross bằng chuột (click 2 điểm)
   - Chọn các thông số cần hiển thị khi chạy (FPS, count, orientation...)
   - Bấm "Lưu/Khóa" → đóng dialog, ROI + line-cross bị FIX, lưu vào config file
   - Các lần mở app sau tự động load lại ROI đã khóa, không hỏi lại

4. RUN / STOP THUẬT TOÁN
   - Nút Run chỉ sáng khi: Connected + Camera Config đã lưu +
     ROI/line-cross đã khai báo và khóa (điều kiện cụ thể do thuật toán quyết định)
   - Run → chạy đếm dùng ROI đã khóa, RESET số liệu về 0, overlay ROI/line-cross
     hiển thị mờ (semi-transparent) trên khung hình khi đang chạy
   - Stop → dừng thuật toán, đứng hình tại frame cuối cùng
   - Run lại → reset toàn bộ số liệu, chạy lại từ đầu

RECORD — độc lập hoàn toàn, hoạt động song song bất kỳ lúc nào kể từ khi
Connected (dù đang ở Camera Config, chưa Run, hay đang Run), chạy trên thread
riêng, không ảnh hưởng display/inference.
```

---

## 4. Quy tắc khóa UI (rất quan trọng — tránh xung đột trạng thái)

**Khi thuật toán đang RUN:**
- Nút "Camera config" → **disabled, mờ đi**
- Nút "Cấu hình ROI / Object counting" → **disabled, mờ đi**
- Chỉ Stop mới mở khóa lại được 2 nút trên
- Nút Record vẫn hoạt động bình thường (không bị ảnh hưởng)

**Khi thuật toán đang STOP:**
- Camera config và Object Counting Config đều mở được bình thường
- Sau khi Save ở 1 trong 2 mục trên, nếu trước đó đang Run → đã bị Stop rồi
  (không có trường hợp Save trong lúc đang Run vì nút đã bị khóa)

**Quy tắc chung:** Mọi thay đổi config (dù là camera hay ROI) đều yêu cầu
thuật toán ở trạng thái Stop trước → không phân biệt loại config nặng/nhẹ,
không cho áp dụng runtime khi đang Run.

---

## 5. Xử lý sự cố mất kết nối

- Camera mất kết nối giữa chừng (dù đang Run hay Stop):
  - Đứng hình tại frame cuối cùng nhận được
  - Hiển thị cảnh báo rõ ràng trên UI
  - Thuật toán (nếu đang Run) **tự động dừng**
  - Yêu cầu người dùng bấm Connect lại từ đầu
- Nếu đang Record lúc mất kết nối: đóng file video đúng cách (flush +
  release VideoWriter) để tránh hỏng file.

---

## 6. Bảng ma trận trạng thái

| Trạng thái | Video hiển thị | ROI/line hiện overlay? | Nút Run | Nút Camera/ROI config | Record |
|---|---|---|---|---|---|
| Disconnected | Không | - | Disabled | Disabled | Disabled |
| Connected, chưa khóa ROI | Live | Không | Disabled | Enabled | Enabled |
| Connected, ROI đã khóa, Stop | Live | Không (chỉ hiện khi Run) | **Enabled** | Enabled | Enabled |
| Đang Run | Live + overlay kết quả | Có (mờ, đè lên bounding box) | Đổi thành "Stop" | **Disabled, mờ** | Enabled |
| Đã Stop sau khi Run | Đứng hình frame cuối | Có (giữ nguyên) | Enabled (bấm lại → reset) | Enabled | Enabled |
| Mất kết nối | Đứng hình frame cuối + cảnh báo | - | Disabled | Disabled | Tự đóng file nếu đang ghi |

---

## 7. Cấu trúc file config đề xuất (config.yaml)

```yaml
camera:
  source: 0
  resolution: [1280, 720]
  fps_target: 30
  exposure: auto
  rotation_deg: 0

roi:
  locked: true
  region: [[120, 80], [520, 80], [520, 400], [120, 400]]   # polygon points
  line_cross: [[120, 240], [520, 240]]                      # 2 điểm

inference:
  model_path: "models/weights/best.pt"
  confidence_threshold: 0.5
  orientation_classes: ["correct", "incorrect", "unknown"]
  display_overlays: ["fps", "count", "orientation"]

pipeline:
  queue_maxsize: 2
  drop_old_frames: true

recording:
  save_raw: true
  save_annotated: false
  output_dir: "recordings/"
```

---

## 8. Yêu cầu kỹ thuật xử lý (nhắc lại từ phần pipeline)

- Kiến trúc Producer-Consumer đa luồng: CaptureWorker → InferenceWorker →
  GUI Main Thread, giao tiếp qua Qt Signal/Slot, queue nhỏ (maxsize 1-2) với
  drop-frame cũ để tránh tích lũy độ trễ.
- Display KHÔNG được block inference và ngược lại.
- Recording chạy trên thread riêng (VideoWriter), độc lập hoàn toàn với
  display/inference — bật/tắt bất kỳ lúc nào không phụ thuộc Run/Stop.
- Đo và log: FPS từng giai đoạn (capture/inference/display), latency
  end-to-end, frame drop rate — phục vụ báo cáo luận văn.

---

## 9. Việc cần Claude Code làm

1. Dựng cấu trúc project (gui/, core/, models/, utils/, config.yaml)
2. Viết state machine quản lý 3 trục (Connect / Record / Run-Stop) theo đúng
   bảng ma trận trạng thái ở mục 6, đảm bảo enable/disable đúng theo mục 4
3. Viết màn hình chính theo wireframe: khung video bên trái, panel số liệu
   bên phải, các nút điều khiển dưới khung video
4. Viết dialog/overlay vẽ ROI bằng chuột (phương án che lên khung video hiện
   tại), có nút Lưu/Khóa để commit vào config.yaml
5. Viết dialog Camera Config riêng (exposure, màu, xoay)
6. Viết CaptureWorker, InferenceWorker (placeholder model), RecordWorker
   theo đúng kiến trúc đa luồng ở mục 8
7. Viết cơ chế xử lý mất kết nối (mục 5)
8. Viết README hướng dẫn cài đặt/chạy

Model inference giai đoạn này chỉ cần interface rõ ràng (input: frame, output:
annotated_frame + count + orientation_list), có thể dùng giá trị giả lập/random
để test toàn bộ luồng UI trước khi tích hợp model thật.
