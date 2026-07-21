# PROJECT SPEC â Bowl Feeder Virtual Sensor

> **CÃ¡ch dÃ¹ng file nÃ y:** Äáº·t file á» gá»c repo. DÃ¡n toÃ n bá» (hoáº·c trá» Claude Code
> tá»i file nÃ y) vÃ  yÃªu cáº§u: *"Scaffold toÃ n bá» project skeleton theo PROJECT_SPEC.md.
> Táº¡o Äáº§y Äá»§ thÆ° má»¥c, file config, vÃ  cÃ¡c file .py dáº¡ng STUB (docstring + interface +
> TODO), CHÆ¯A implement logic thuáº­t toÃ¡n."*

---

## 0. TÃ³m táº¯t

Luáº­n vÄn tháº¡c sÄ©: **"Virtual Sensor for Output Part Counting in Bowl Feeders using
Computer Vision towards Smart Manufacturing"**. Há» thá»ng dÃ¹ng model YOLO (ÄÃ£ train sáºµn)
cháº¡y trÃªn video trá»±c tiáº¿p tá»« camera cÃ´ng nghiá»p MindVision Äá» **Äáº¿m** vÃ  **phÃ¢n loáº¡i
hÆ°á»ng (orientation)** cá»§a á»c/vÃ­t trÃªn track xoáº¯n á»c cá»§a bowl feeder, Äá»ng thá»i phÃ¡t tÃ­n
hiá»u Äiá»u khiá»n **air nozzle** (qua PLC) Äá» loáº¡i bá» part sai hÆ°á»ng â thay cho trap
mechanism cÆ¡ khÃ­.

**Ná»n táº£ng:** Python + PySide6 (GUI desktop), cháº¡y trÃªn Windows, ÄÃ³ng gÃ³i PyInstaller.

---

## 1. NguyÃªn táº¯c kiáº¿n trÃºc (Báº®T BUá»C â Claude Code pháº£i tuÃ¢n thá»§ khi sinh code)

Kiáº¿n trÃºc **4 layer**, layer trÃªn chá» gá»i xuá»ng layer dÆ°á»i, khÃ´ng bao giá» ngÆ°á»£c láº¡i:

```
LAYER 4  ui/             â PySide6, chá» hiá»n thá». Nháº­n dá»¯ liá»u qua Signal.
LAYER 3  application/    â Service singleton (camera/inference/config), broadcast Signal.
LAYER 2  core/           â Thuáº­t toÃ¡n Äáº¿m/tracking/orientation. Äá»C Láº¬P GUI + hardware.
LAYER 1  infrastructure/ â Camera SDK, YOLO engine, storage/logging.
```

Quy táº¯c báº¥t biáº¿n:

1. **`core/` TUYá»T Äá»I khÃ´ng import `PySide6` hay báº¥t cá»© gÃ¬ tá»« `ui/`.** Pháº£i cháº¡y/test
   ÄÆ°á»£c Äá»c láº­p báº±ng script thuáº§n (khÃ´ng GUI) trÃªn video máº«u.
2. **Camera vÃ  model YOLO chá» cÃ³ 1 chá»§ sá» há»¯u duy nháº¥t** â service singleton á»
   `application/`. KhÃ´ng page/module nÃ o tá»± gá»i SDK camera hay load model trá»±c tiáº¿p.
   CÃ¡c nÆ¡i khÃ¡c chá» *subscribe* nháº­n dá»¯ liá»u qua Signal.
3. **KHÃNG hardcode.** Má»i tham sá» (threshold, ROI, exposure, ÄÆ°á»ng dáº«n, Äá» trá»...)
   Äá»c tá»« `config/settings.yaml` qua `config_service`. KhÃ´ng viáº¿t sá» cá»©ng trong code.
4. **Toáº¡ Äá» hÃ¬nh há»c chuáº©n hoÃ¡ 0..1** theo chiá»u di chuyá»n, khÃ´ng dÃ¹ng pixel tuyá»t Äá»i
   (Äá» khÃ´ng phá»¥ thuá»c resolution).
5. **Type hint** cho má»i public function. TÃªn hÃ m/biáº¿n tiáº¿ng Anh.

---

## 2. CÃ¢y thÆ° má»¥c cáº§n táº¡o

```
bowl_feeder_vision/
âââ .vscode/
â   âââ settings.json
â   âââ launch.json
â   âââ extensions.json
âââ config/
â   âââ settings.yaml
âââ core/
â   âââ __init__.py
â   âââ preprocessing.py          # letterbox/resize/normalize, crop ROI
â   âââ postfilter.py             # confidence filter, NMS, ROI filter
â   âââ orientation_classifier.py # phÃ¢n loáº¡i hÆ°á»ng + majority voting
â   âââ tracker.py                # Kalman-based tracking, gÃ¡n ID xuyÃªn frame
â   âââ kalman.py                 # Kalman filter [x,y,vx,vy] constant-velocity
â   âââ counter.py                # zone-based + line-crossing counting logic
â   âââ zone_manager.py           # quáº£n lÃ½ zone/line, kiá»m tra crossing
â   âââ pipeline_result.py        # dataclass ÄÃ³ng gÃ³i káº¿t quáº£ má»i frame
âââ infrastructure/
â   âââ __init__.py
â   âââ camera/
â   â   âââ __init__.py
â   â   âââ base_camera.py        # interface CameraSource (abstract)
â   â   âââ mindvision_camera.py  # wrap mvsdk
â   â   âââ video_file_camera.py  # giáº£ láº­p nguá»n tá»« video (test offline)
â   âââ inference/
â   â   âââ __init__.py
â   â   âââ yolo_engine.py        # wrap Ultralytics: load + predict
â   âââ storage/
â       âââ __init__.py
â       âââ event_logger.py       # ghi CSV: timestamp, id, class, orientation, conf
â       âââ exporter.py           # export bÃ¡o cÃ¡o CSV/Excel
âââ application/
â   âââ __init__.py
â   âââ config_service.py         # single source of truth, Äá»c/validate/ghi + Signal
â   âââ camera_service.py         # singleton sá» há»¯u camera, broadcast frame
â   âââ inference_service.py      # singleton cháº¡y pipeline core, broadcast result
â   âââ calibration_service.py    # phá»¥c vá»¥ tool calib
âââ ui/
â   âââ __init__.py
â   âââ main_window.py            # sidebar + QStackedWidget, Äiá»u phá»i page
â   âââ navigation/
â   â   âââ __init__.py
â   â   âââ sidebar.py
â   âââ pages/
â   â   âââ __init__.py
â   â   âââ base_page.py          # interface: on_enter/on_leave/refresh
â   â   âââ live_page.py          # video + overlay + sá» Äáº¿m real-time
â   â   âââ calibration_page.py   # calib camera, ROI editor, exposure, test-on-sample
â   â   âââ config_page.py        # chá»nh + lÆ°u config (RT vs RS)
â   â   âââ model_manager_page.py # load/benchmark weight
â   â   âââ logs_page.py          # xem lá»ch sá»­, export
â   â   âââ about_page.py
â   âââ widgets/
â   â   âââ __init__.py
â   â   âââ video_view.py         # render frame + overlay (dÃ¹ng chung Live & Calib)
â   â   âââ slider_with_label.py
â   âââ theme/
â       âââ dark.qss
âââ utils/
â   âââ __init__.py
â   âââ config_loader.py
â   âââ thread_safe_queue.py
âââ tools/
â   âââ run_pipeline_offline.py   # cháº¡y core trÃªn video máº«u, KHÃNG GUI (Äo accuracy)
âââ tests/
â   âââ __init__.py
â   âââ test_counter.py
â   âââ test_tracker.py
â   âââ test_zone_manager.py
âââ data/samples/                 # video máº«u (khÃ´ng commit)
âââ models/                       # weight YOLO .pt (khÃ´ng commit)
âââ output/                       # log, annotated video (khÃ´ng commit)
âââ docs/
â   âââ algorithm.md              # mÃ´ táº£ chi tiáº¿t thuáº­t toÃ¡n Äáº¿m
âââ .venv/                        # (khÃ´ng commit)
âââ main.py                       # entry point
âââ requirements.txt
âââ .gitignore
âââ CLAUDE.md
âââ PROJECT_SPEC.md               # file nÃ y
âââ README.md
```

Má»i thÆ° má»¥c package cáº§n `__init__.py` rá»ng.

---

## 3. TrÃ¡ch nhiá»m tá»«ng module (táº¡o STUB â docstring + interface + TODO)

### core/ (lÃµi khoa há»c â Æ°u tiÃªn test Äá»c láº­p)

- **preprocessing.py** â Nháº­n frame BGR, tráº£ tensor sáºµn sÃ ng cho YOLO. Letterbox/resize
  vá» `model.imgsz`, normalize, (tÃ¹y chá»n) crop theo ROI. Ghi rÃµ cÃ´ng thá»©c letterbox Äá»
  háº­u xá»­ lÃ½ decode box ÄÃºng.
- **postfilter.py** â Lá»c detection thÃ´: confidence threshold, NMS, loáº¡i box ngoÃ i ROI.
- **orientation_classifier.py** â XÃ¡c Äá»nh hÆ°á»ng tá»« class YOLO. Gá»p nhiá»u frame cá»§a cÃ¹ng
  track ID báº±ng **majority voting** (chá»ng nhiá»u 1-frame). Chá»t orientation táº¡i Zone 1.
- **kalman.py** â Kalman filter mÃ´ hÃ¬nh constant-velocity, tráº¡ng thÃ¡i `[x, y, vx, vy]`.
  HÃ m `predict()`, `update(measurement)`. Tham sá» `Q` (process noise), `R` (measurement
  noise) Äá»c tá»« config. Tráº£ vá» cáº£ vá» trÃ­ lá»c mÆ°á»£t láº«n **váº­n tá»c Æ°á»c lÆ°á»£ng** (dÃ¹ng canh
  timing thá»i).
- **tracker.py** â Multi-object tracking dÃ¹ng Kalman. GÃ¡n ID, ghÃ©p detectionâtrack theo
  khoáº£ng cÃ¡ch, giá»¯ track khi YOLO miss táº¡m thá»i (`max_missed_frames`). Single-file nÃªn
  logic ÄÆ¡n giáº£n (thÆ°á»ng 1 track active á» vÃ¹ng quyáº¿t Äá»nh).
- **zone_manager.py** â Quáº£n lÃ½ ROI/zone/line tá»« config (toáº¡ Äá» 0..1). HÃ m kiá»m tra
  track crossing line_1/line_2, xÃ¡c Äá»nh track Äang á» zone nÃ o, phÃ¡t hiá»n chuá»i chuyá»n
  zone há»£p lá» (zone1âzone2âzone3).
- **counter.py** â Logic Äáº¿m zone-based + line-crossing:
  - Táº¡i **line_1**: chá»t NG/OK (latch 1 láº§n/ID), phÃ¡t yÃªu cáº§u trigger.
  - Trong **zone_2**: dÃ¹ng váº­n tá»c Kalman tÃ­nh thá»i Äiá»m thá»i Äá»ng
    (`t_ETA = s_remaining / v`; phÃ¡t lá»nh khi `t_ETA == t_delay_total`).
  - Táº¡i **zone_3 entry**: OK part â `count += 1`.
  - Äáº¿m táº¡i Zone 3 (thiáº¿t káº¿ ÄÃ£ chá»t). Khi bÃ¡o cÃ¡o cáº§n tÃ¡ch lá»i phÃ¢n loáº¡i vs lá»i timing.
- **pipeline_result.py** â `@dataclass`: frame annotated, danh sÃ¡ch detection+track,
  sá» Äáº¿m hiá»n táº¡i (tá»ng + theo orientation), event má»i, FPS (camera & model riÃªng).

### infrastructure/

- **base_camera.py** â Abstract `CameraSource`: `open()`, `close()`, `read() -> frame`,
  `set_exposure()`, `set_gain()`. Cáº£ MindVision vÃ  VideoFile Äá»u implement interface nÃ y.
- **mindvision_camera.py** â Wrap `mvsdk`. STUB: ghi TODO chá» gá»i SDK tháº­t.
- **video_file_camera.py** â Äá»c frame tá»« file video (cv2.VideoCapture), há» trá»£ loop.
  DÃ¹ng Äá» test offline khÃ´ng cáº§n camera tháº­t. **Implement ÄÆ°á»£c ngay** (khÃ´ng phá»¥ thuá»c SDK).
- **yolo_engine.py** â Wrap Ultralytics: load weight tá»« config, `predict(frame)`, Äáº·t
  timer Äo `t_inference` thá»±c táº¿. Tráº£ detection thÃ´.
- **event_logger.py / exporter.py** â Ghi/xuáº¥t log káº¿t quáº£.

### application/ (service singleton, dÃ¹ng QObject + Signal)

- **config_service.py** â Äá»c `settings.yaml`, validate báº±ng pydantic schema, cung cáº¥p
  API `get(key)` / `update(key, value)`. PhÃ¢n biá»t trÆ°á»ng `[RT]` (Ã¡p dá»¥ng ngay) vs `[RS]`
  (cáº§n restart pipeline). PhÃ¡t Signal `config_changed`. **ÄÃ¢y lÃ  module ná»n â lÃ m trÆ°á»c tiÃªn.**
- **camera_service.py** â Singleton, sá» há»¯u duy nháº¥t camera handle. Cháº¡y camera trong
  QThread, broadcast frame qua Signal `frame_ready(np.ndarray)`. Nhiá»u page subscribe.
- **inference_service.py** â Subscribe frame tá»« camera_service, cháº¡y pipeline `core/`
  trong thread riÃªng, broadcast Signal `result_ready(PipelineResult)`.
- **calibration_service.py** â Preview thÃ´ + tool calib, tÃ¡ch khá»i luá»ng cháº¡y chÃ­nh.

### ui/ (chá» hiá»n thá», khÃ´ng chá»©a logic tÃ­nh toÃ¡n)

- **main_window.py** â Sidebar + `QStackedWidget`. Chuyá»n page = Äá»i index (giá»¯ state,
  khÃ´ng huá»·/táº¡o láº¡i). Gá»i `on_enter()`/`on_leave()` cá»§a page.
- **base_page.py** â Interface: `on_enter()`, `on_leave()`, `refresh()`.
- **video_view.py** â Render frame + overlay (bbox, track ID, zone/line, váº­n tá»c).
  DÃ¹ng `QGraphicsView`. DÃ¹ng chung Live & Calibration. Update qua Signal, KHÃNG gá»i
  camera/model trá»±c tiáº¿p.
- CÃ¡c page cÃ²n láº¡i: táº¡o STUB layout, chÆ°a cáº§n Äáº§y Äá»§ widget.

### tools/run_pipeline_offline.py

Script cháº¡y `core/` pipeline trÃªn video máº«u **khÃ´ng GUI**: Äá»c video â YOLO â core â
in sá» Äáº¿m + xuáº¥t log. DÃ¹ng Äá» validate thuáº­t toÃ¡n vÃ  Äo accuracy/precision-recall so vá»i
ground truth. **ÄÃ¢y lÃ  cÃ´ng cá»¥ ÄÃ¡nh giÃ¡ chÃ­nh cho luáº­n vÄn.**

---

## 4. Ná»i dung file config (táº¡o Äáº§y Äá»§, khÃ´ng pháº£i stub)

### config/settings.yaml

```yaml
app:
  name: "Bowl Feeder Virtual Sensor"
  version: "0.1.0"
  ui_language: "vi"                 # [RT]

source:
  mode: "video_file"                # [RS] "camera" | "video_file"
  video_file:
    path: "data/samples/track_01.mp4"
    loop: true
    playback_fps: null              # null = fps gá»c

camera:
  serial: ""                        # [RS] rá»ng = camera Äáº§u tiÃªn
  resolution: [1280, 1024]          # [RS]
  pixel_format: "BGR8"              # [RS]
  target_fps: 60                    # [RS]
  exposure_ms: 5.0                  # [RT]
  gain: 1.0                         # [RT]
  auto_exposure: false              # [RT]
  trigger_mode: "continuous"        # [RS] "continuous" | "hardware_trigger"

model:
  weights_path: "models/screw_yolo.pt"   # [RS]
  device: "cuda:0"                  # [RS] "cuda:0" | "cpu"
  imgsz: 640                        # [RS]
  conf_threshold: 0.35              # [RT]
  iou_threshold: 0.50               # [RT]
  half_precision: true              # [RS]
  class_map:
    0: "screw_ok"
    1: "screw_ng"

geometry:
  motion_axis: "x"
  motion_direction: "positive"
  roi:                              # [RT]
    x_min: 0.05
    x_max: 0.95
    y_min: 0.30
    y_max: 0.70
  line_1: 0.45                      # [RT] chá»t NG/OK -> trigger
  line_2: 0.75                      # [RT] vá» trÃ­ nozzle
  zones:
    zone1: [0.05, 0.45]
    zone2: [0.45, 0.75]
    zone3: [0.75, 0.95]

tracking:
  method: "kalman"
  kalman:
    model: "constant_velocity"      # tráº¡ng thÃ¡i [x, y, vx, vy]
    process_noise_q: 1.0            # [RT]
    measurement_noise_r: 10.0       # [RT]
    max_missed_frames: 5
  association:
    max_match_distance_px: 60
  velocity_estimation:
    smoothing_window: 5

counting:
  count_at: "zone3_entry"           # [RT] Äáº¿m OK part vÃ o Zone 3
  latch_decision_once: true         # 1 track ID chá»t 1 láº§n táº¡i line_1

orientation:
  decision_point: "zone1"
  majority_voting: true
  min_votes: 3

# Äá» trá» há» thá»ng â placeholder cÃ³ cÄn cá»©, Äo láº¡i thá»±c nghiá»m sau.
# TÃ¡ch nhá» tá»«ng khÃ¢u; t_total tÃ­nh TRONG CODE (khÃ´ng ghi cá»©ng tá»ng).
# NguyÃªn táº¯c "tÃ­nh dÆ°": cá»ng safety_margin_ms lÃ m biÃªn worst-case.
system_latency:
  t_camera_ms: 10                   # [RS]
  t_inference_ms: 20                # [RS] Äo báº±ng chÃ­nh pipeline
  t_pc_to_plc_ms: 12                # [RS]
  t_plc_scan_ms: 8                  # [RS]
  t_valve_ms: 15                    # [RS]
  safety_margin_ms: 10              # [RT] pháº§n "tÃ­nh dÆ°"

actuation:
  enabled: false                    # [RT] false khi test offline (chá» log)
  fire_lead_bias_ms: 5              # [RT] thiÃªn lá»ch thá»i Sá»M (biÃªn an toÃ n)
  pulse_duration_ms: 30             # [RT] Äá» dÃ i xung khÃ­ phá»§ cá»­a sá» part qua nozzle
  plc:
    protocol: "modbus_tcp"          # [RS]
    ip: "192.168.0.10"              # [RS]
    port: 502                       # [RS]
    trigger_register: 0             # [RS]

logging:
  event_log_path: "output/events.csv"
  save_annotated_video: true        # [RT]
  save_frames_on_ng: true           # [RT]
  log_level: "INFO"                 # [RT]

pipeline:
  frame_queue_size: 2               # nhá» + drop-old Äá» trÃ¡nh trá» tÃ­ch luá»¹
  result_queue_size: 4
  drop_frames_when_full: true

ui:
  theme: "dark"                     # [RT]
  qss_path: "ui/theme/dark.qss"     # [RT]
  video_view_fps: 30                # [RT] tÃ¡ch khá»i fps xá»­ lÃ½
  default_page: "live"
  show_debug_overlay: true          # [RT]
```

### .vscode/settings.json

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv/Scripts/python.exe",
  "python.terminal.activateEnvironment": true,
  "python.analysis.typeCheckingMode": "basic",
  "python.analysis.autoImportCompletions": true,
  "editor.formatOnSave": true,
  "editor.defaultFormatter": "charliermarsh.ruff",
  "[python]": {
    "editor.codeActionsOnSave": { "source.organizeImports": "explicit" }
  },
  "files.exclude": { "**/__pycache__": true, "**/*.pyc": true }
}
```

### .vscode/launch.json

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Run App (main.py)",
      "type": "debugpy",
      "request": "launch",
      "program": "${workspaceFolder}/main.py",
      "console": "integratedTerminal",
      "justMyCode": false
    },
    {
      "name": "Run Core Pipeline (offline, no GUI)",
      "type": "debugpy",
      "request": "launch",
      "program": "${workspaceFolder}/tools/run_pipeline_offline.py",
      "console": "integratedTerminal"
    }
  ]
}
```

### .vscode/extensions.json

```json
{
  "recommendations": [
    "ms-python.python",
    "ms-python.vscode-pylance",
    "charliermarsh.ruff",
    "redhat.vscode-yaml"
  ]
}
```

### requirements.txt

```txt
# Core CV/ML
ultralytics
opencv-python
numpy
# GUI
PySide6
# Kalman / khoa há»c
filterpy
scipy
# Config / tiá»n Ã­ch
PyYAML
pydantic
# PLC (giai Äoáº¡n sau)
pymodbus
# ÄÃ³ng gÃ³i (giai Äoáº¡n cuá»i)
# pyinstaller
```

### .gitignore

```gitignore
.venv/
__pycache__/
*.pyc
output/
*.log
models/*.pt
data/samples/*.mp4
.vscode/*.local
CLAUDE.local.md
```

### CLAUDE.md

```markdown
# Bowl Feeder Virtual Sensor â Project Context

## Má»¥c tiÃªu
Luáº­n vÄn tháº¡c sÄ©: virtual sensor Äáº¿m + phÃ¢n loáº¡i orientation á»c/vÃ­t trÃªn
vibratory bowl feeder báº±ng computer vision (YOLO ÄÃ£ train sáºµn) + air nozzle rejection.

## Kiáº¿n trÃºc (Báº®T BUá»C)
- 4 layer: infrastructure/ -> core/ -> application/ -> ui/
- Layer trÃªn chá» gá»i xuá»ng layer dÆ°á»i, KHÃNG ngÆ°á»£c láº¡i.
- core/ TUYá»T Äá»I khÃ´ng import PySide6 hay ui/ (pháº£i test Äá»c láº­p).
- Camera/model chá» 1 chá»§ sá» há»¯u: service singleton á» application/.
- KHÃNG hardcode â má»i tham sá» Äá»c tá»« config/settings.yaml.
- Toáº¡ Äá» hÃ¬nh há»c chuáº©n hoÃ¡ 0..1, khÃ´ng pixel tuyá»t Äá»i.

## Stack
Python + PySide6 (GUI, Windows), Ultralytics YOLO, MindVision (mvsdk),
Kalman filter (tracking), PLC qua Modbus TCP (giai Äoáº¡n sau).

## Thuáº­t toÃ¡n Äáº¿m
Zone-based 3 zone + line-crossing. Zone1 detect/classify -> Line1 chá»t NG/OK
-> Zone2 Æ°á»c lÆ°á»£ng váº­n tá»c (Kalman) canh timing thá»i -> Line2 nozzle
-> Zone3 Äáº¿m OK part. Chi tiáº¿t: docs/algorithm.md.

## Quy Æ°á»c
- Type hint cho má»i public function. TÃªn hÃ m/biáº¿n tiáº¿ng Anh.
- Comment "táº¡i sao" báº±ng tiáº¿ng Viá»t ÄÆ°á»£c.

## Tráº¡ng thÃ¡i
Äang scaffold skeleton. Táº¡o STUB (docstring + interface + TODO), CHÆ¯A implement
logic thuáº­t toÃ¡n. Æ¯u tiÃªn: config_service Äá»c/validate settings.yaml trÆ°á»c.
```

---

## 5. Thá»© tá»± scaffold Äá» xuáº¥t (cho Claude Code)

1. Táº¡o toÃ n bá» cÃ¢y thÆ° má»¥c + `__init__.py`.
2. Táº¡o Äáº§y Äá»§ cÃ¡c file config má»¥c 4 (settings.yaml, .vscode/*, requirements.txt,
   .gitignore, CLAUDE.md, README.md).
3. Táº¡o STUB táº¥t cáº£ file `.py` vá»i: docstring mÃ´ táº£ trÃ¡ch nhiá»m (má»¥c 3), chá»¯ kÃ½ hÃ m
   (interface) cÃ³ type hint, thÃ¢n hÃ m `raise NotImplementedError` hoáº·c `# TODO`.
4. **Implement ÄÆ°á»£c ngay (khÃ´ng pháº£i stub):**
   - `utils/config_loader.py` + `application/config_service.py` (Äá»c + validate YAML).
   - `infrastructure/camera/base_camera.py` (interface) + `video_file_camera.py`.
   - `core/pipeline_result.py` (dataclass).
   - `core/zone_manager.py` (hÃ¬nh há»c zone/line tá»« config â logic thuáº§n, khÃ´ng cáº§n model).
5. Äá» STUB (implement sau khi bÃ n tiáº¿p): `kalman.py`, `tracker.py`, `counter.py`,
   `orientation_classifier.py`, `yolo_engine.py`, `mindvision_camera.py`, toÃ n bá» `ui/`.

---

## 6. RÃ ng buá»c & lÆ°u Ã½ khoa há»c (khÃ´ng ÄÆ°á»£c vi pháº¡m khi sinh code)

- `actuation.enabled=false` máº·c Äá»nh: giai Äoáº¡n hiá»n táº¡i test offline, "thá»i" chá» lÃ 
  event ghi log, chÆ°a cÃ³ khÃ­ tháº­t. Logic thuáº­t toÃ¡n validate ÄÆ°á»£c, nhÆ°ng **Äá» chÃ­nh xÃ¡c
  timing váº­t lÃ½ chÆ°a** (vÃ¬ `system_latency` Äang lÃ  giáº£ Äá»nh).
- `system_latency` lÃ  **placeholder cÃ³ cÄn cá»© tá»« tÃ i liá»u hÃ£ng**, sáº½ thay báº±ng sá» Äo
  thá»±c nghiá»m. KhÃ´ng ÄÆ°á»£c coi lÃ  káº¿t quáº£ cuá»i.
- Con sá» Äáº¿m (Zone 3) phá»¥ thuá»c cáº£ phÃ¢n loáº¡i láº«n timing thá»i â khi lÃ m pháº§n ÄÃ¡nh giÃ¡,
  tÃ¡ch riÃªng 2 loáº¡i lá»i nÃ y.
- Má»i tham sá» trong `settings.yaml` pháº£i quÃ©t thá»­ ÄÆ°á»£c (sensitivity analysis) â ÄÃ³ lÃ 
  lÃ½ do khÃ´ng hardcode.
