# Bowl Feeder Vision Sensor — Repository Architectural Rules (PROJECT-LOCAL)

Quy tắc nội bộ cho `D:/masters_thesis/bowl_feeder_vision_sensor` (được học viên chốt ngày 2026-12-02). Mọi agent làm việc trên mã nguồn phải đọc và tuân thủ các quy tắc này cùng với `D:/masters_thesis/AGENTS.md` và `D:/masters_thesis/reports/project_handoff/PROJECT_STATE.md`.

1. **Một Pipeline duy nhất (Single Pipeline Rule):**
   - Mọi nguồn ảnh (`synthetic`, `video`, `mindvision`) và mọi chế độ chạy (`CLI`, `preview`, `ui`) đều phải đi qua `bowlfeeder.application.pipeline.Pipeline`.
   - Không viết vòng lặp đọc/xử lý frame riêng bên ngoài `Pipeline`.

2. **Tầng UI (`bowlfeeder.ui`) là adapter tầng ngoài:**
   - Cho phép package `bowlfeeder.ui` trong `tools/check_boundaries.py`, đồng thời vẫn chặn `import ui` legacy ở top-level.
   - `bowlfeeder.ui` chỉ đọc dữ liệu qua `StepObserver` (read-only) và điều khiển chạy/tạm dừng/dừng qua `RunControl`.
   - Không đặt logic vision/sensing trong `bowlfeeder.ui` và không sửa kết quả đếm của `VirtualSensor`.

3. **Toàn vẹn đo lường, thời gian & hệ tọa độ:**
   - Tách hoàn toàn chi phí render/serialize của UI khỏi `processing_duration_s` và thuật toán; không làm sai lệch FPS xử lý hay `source_time_s` (`VIDEO_PTS`, `HOST_MONOTONIC`, `SYNTHETIC`).
   - Quy ước rõ hệ tọa độ **analysis-frame (sau ROI)** cho `vision` (detector/tracker) và `sensing` (trap/passage observers).

4. **Lean & Modular:**
   - `RunConfig` tổ chức theo domain lồng nhau (`source`, `vision`, `sensing`, `runtime`, `logging`), không dùng struct phẳng hay giá trị giả (`width=1, height=1`).
   - `bowlfeeder.main` là composition root duy nhất; không hardcode `"mode": "synthetic_smoke"` cho các chế độ khác.
   - Mọi thay đổi phải giữ pass `pytest`, `ruff check .`, `ruff format --check .`, và `tools/check_boundaries.py`. (Ngưỡng chi tiết cho lean code sẽ chốt bổ sung sau.)

5. **Lưu artifact (Cách A — Explicit Save):**
   - Không tự động lưu mọi lần test nháp.
   - Hỗ trợ lưu tường minh (Save Run / Auto-save tùy chọn) vào `output/runs/<run_id>/`; không ghi đè dữ liệu của các lần chạy cũ.
