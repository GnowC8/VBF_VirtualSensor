# Bản mô tả kiến trúc hệ thống Bowl Feeder Virtual Sensor

## 1. Mục tiêu hệ thống

Hệ thống hướng đến một cảm biến ảo dùng thị giác máy tính để:

1. nhận frame từ camera MindVision hoặc video offline;
2. phát hiện và theo dõi chi tiết chuyển động của phôi;
3. quan sát hành vi của phôi tại vùng bẫy cơ khí;
4. xác nhận sự kiện phôi đi qua đầu ra;
5. liên kết bằng chứng trap và passage;
6. đếm theo sự kiện, đo throughput và lưu bằng chứng nghiên cứu.

Kiến trúc hiện tại là **Modular Monolith**: một ứng dụng Python chạy trong một
process, chia thành các module có trách nhiệm và chiều phụ thuộc rõ ràng. Đây chưa
phải hệ thống xử lý ảnh hoàn chỉnh; Phase 1 mới tạo nền tảng có thể kiểm thử.

## 2. Cấu trúc toàn repository

```text
bowl_feeder_vision_sensor/
├── src/
│   └── bowlfeeder/                 Package runtime duy nhất
│       ├── core/                   Hợp đồng và dữ liệu nền tảng
│       ├── acquisition/            Nguồn frame
│       ├── vision/                 Xử lý ảnh, detection, tracking
│       ├── sensing/                Passage, trap, correlation, counting
│       ├── application/            Điều phối use case/runtime
│       ├── main.py                 Composition root và CLI
│       ├── __main__.py             Entry point cho `python -m bowlfeeder`
│       ├── __init__.py             Khai báo package
│       ├── README.md               Hướng dẫn riêng cho package
│       └── py.typed                Metadata type hints
├── configs/                        Cấu hình chạy có phiên bản schema
├── experiments/                    Quy ước thí nghiệm tương lai
├── tests/                          Kiểm thử contract, pipeline, CLI, boundary
├── tools/                          Công cụ kiểm tra kiến trúc repository
├── docs/architecture/              Quyết định và báo cáo kiến trúc
├── dataset/                        Dữ liệu nghiên cứu, hiện trống
├── models/                         Model/weight, hiện trống
├── samples/                        Video/ảnh mẫu, hiện trống
├── output/                         Kết quả chạy, hiện trống
├── pyproject.toml                  Packaging, dependency và cấu hình công cụ
├── README.md                       Hướng dẫn ở cấp repository
├── AGENTS.md                       Quy tắc phát triển trong repository
└── .venv/                          Môi trường Python cục bộ, không thuộc source
```

`src/bowlfeeder.egg-info/`, `build/`, `dist/`, `.pytest_cache/` và `.ruff_cache/`
là dữ liệu do công cụ sinh. Chúng không phải module nghiệp vụ và có thể tạo lại.

## 3. Vì sao có `src/bowlfeeder`

Hai tầng này có hai vai trò khác nhau:

- `src/` tách code có thể import khỏi README, tests, dữ liệu và công cụ repository.
- `bowlfeeder/` là namespace Python sở hữu các module của ứng dụng.

Do đó import có dạng:

```python
from bowlfeeder.core.models import FramePacket
```

Các folder `core`, `vision` hoặc `application` không được đưa ngang hàng với
`bowlfeeder`, vì khi đó chúng trở thành nhiều top-level package mang tên quá chung.
Một package ngang hàng trong `src/` chỉ hợp lý nếu nó là sản phẩm/thư viện độc lập,
có API, entry point, kiểm thử và vòng đời phát hành riêng.

## 4. Nội dung package `bowlfeeder`

### 4.1. `core/`: ngôn ngữ chung của hệ thống

```text
core/
├── models.py
├── events.py
├── interfaces.py
└── __init__.py
```

`models.py` định nghĩa:

- `FrameStamp`: run, session, source, sequence, source time và timestamp basis;
- `FrameGeometry`: kích thước, pixel format và lịch sử transformation;
- `FramePacket`: geometry, stamp và pixel bytes thuộc quyền sở hữu của ứng dụng;
- `FrameRead`: phân biệt frame, timeout và end-of-stream;
- `BoundingBox`, `Detection`, `Detections`;
- `TrackObservation`, `TrackingStep`;
- `Classification`: OK, NG hoặc Unknown;
- `CountSnapshot`: tổng đếm của một run.

`events.py` định nghĩa:

- `EventKey`: định danh event trong phạm vi run;
- `PassageEvent`: sự kiện crossing đã được policy xác nhận;
- `TrapEvent`: kết luận passed/rejected/unresolved tại trap;
- `EventCorrelation`: liên kết có phiên bản giữa trap và passage event.

`interfaces.py` định nghĩa các port:

- `FrameSource`;
- `Preprocessor`;
- `Detector`;
- `Tracker`;
- `TrapObserver`;
- `PassageObserver`;
- `EventCorrelator`;
- `SensorProjection`;
- `EventSink`.

Quy tắc quan trọng: `core` chỉ import standard library và các module `core` khác.
Nó không phụ thuộc SDK, OpenCV, model framework, YAML hoặc GUI.

### 4.2. `acquisition/`: đưa nguồn ảnh về một hợp đồng

```text
acquisition/
├── synthetic.py
└── __init__.py
```

`SyntheticSource` hiện tạo một chuỗi frame hữu hạn, có sequence và synthetic
source time xác định. Nó phục vụ smoke test kiến trúc.

Trong tương lai, module này sẽ là nơi phù hợp cho:

```text
mindvision.py       Adapter SDK `mvsdk`
video_source.py     Nguồn video offline với timestamp PTS rõ ràng
recorded_source.py  Replay frame đã ghi mà giữ provenance ban đầu
```

Mọi adapter phải trả cùng `FrameRead`. Adapter MindVision phải sao chép pixel ra
bộ nhớ do ứng dụng sở hữu trước khi trả buffer SDK, và phải dọn camera/buffer an
toàn khi lỗi. Pipeline không được biết hàm SDK cụ thể.

### 4.3. `vision/`: từ frame đến tracking timeline

```text
vision/
├── smoke.py
└── __init__.py
```

Hiện tại:

- `IdentityPreprocessor` trả nguyên frame;
- `EmptyDetector` trả zero detections;
- `EmptyTracker` trả zero tracks.

Đây là implementation kiểm tra wiring. Nó không nhận diện vật thể. Khi triển khai
thực, `vision` sẽ chứa preprocessing, detector adapter, tracker và geometry helper.
Detector không được tạo count; tracker không được quyết định trap hoặc passage.

### 4.4. `sensing/`: từ tracking thành giá trị cảm biến ảo

```text
sensing/
├── smoke.py
├── virtual_sensor.py
└── __init__.py
```

`smoke.py` chứa các observer/correlator bị vô hiệu hóa, luôn trả tuple rỗng.

`virtual_sensor.py` chứa phép chiếu đếm theo event:

- chỉ `PassageEvent` được tính vào OK/NG/Unknown;
- `TrapEvent` không tự tăng count;
- cùng `EventKey` và cùng nội dung được coi là replay và không đếm lại;
- cùng key nhưng khác nội dung bị từ chối;
- track ID không được dùng làm event ID hoặc physical identity.

Sau này passage observer và trap observer phải duy trì state độc lập, dùng cùng
một tracking timeline. Việc mất track không được tự diễn giải thành rejected.

### 4.5. `application/`: điều phối một lần chạy

```text
application/
├── pipeline.py
├── runtime.py
├── recorder.py
└── __init__.py
```

`pipeline.py`:

- sở hữu vòng đời `FrameSource`;
- phân biệt timeout với EOF;
- kiểm tra timeline không đi lùi và ghi nhận sequence gap;
- kiểm tra preprocessing có ghi transformation khi geometry đổi;
- truyền cùng một `TrackingStep` cho hai observer;
- kiểm tra event identity và timeline;
- correlation trước khi cập nhật count;
- đóng source trong `finally` khi thành công hoặc lỗi;
- mỗi instance chỉ được chạy một lần.

`runtime.py` đọc YAML bằng safe loader tùy biến, từ chối duplicate key, unknown
key, kiểu sai, số vô hạn và source chưa hỗ trợ. Hiện schema version 1 chỉ cho phép
`source.kind: synthetic`.

`recorder.py` định dạng log JSON và cung cấp `LoggingEventSink`. Nó ghi lại fact
đã được thiết lập; nó không ra quyết định khoa học.

### 4.6. Entry point và composition

`main.py` là nơi duy nhất import và tạo các implementation cụ thể. Nó:

1. nhận lệnh CLI;
2. đọc cấu hình;
3. tạo run ID và session ID mới;
4. compose source, vision components, observers, sensor và sink;
5. chạy pipeline;
6. in structured log ra stderr và summary JSON ra stdout.

`__main__.py` chỉ delegate sang `main()` để hỗ trợ:

```powershell
.venv\Scripts\python.exe -m bowlfeeder ...
```

`__init__.py` không thực hiện runtime wiring hoặc I/O. `py.typed` thông báo cho
type checker rằng package cung cấp type information.

## 5. Luồng dữ liệu

```text
CLI + YAML configuration
          |
          v
   Composition root
          |
          v
     FrameSource
          |
          v
FrameRead(FRAME | TIMEOUT | END)
          |
          v
FramePacket + FrameStamp + FrameGeometry
          |
          v
     Preprocessor
          |
          v
       Detector
          |
          v
        Tracker
          |
          v
  immutable TrackingStep
       /           \
      v             v
TrapObserver   PassageObserver
       \           /
        v         v
     typed events
          |
          v
validate + deduplicate
          |
          v
   EventCorrelator
          |
          v
    VirtualSensor
          |
          v
 EventSink + PipelineSummary
```

Hiện luồng này thực sự chạy, nhưng synthetic source tạo ảnh giả và các vision/
observer implementation trả kết quả rỗng. Vì vậy smoke run hợp lệ phải có count 0.

## 6. Chiều phụ thuộc

| Module đang import | Được import nội bộ |
|---|---|
| `core` | `core` |
| `acquisition` | `core`, `acquisition` |
| `vision` | `core`, `vision` |
| `sensing` | `core`, `sensing` |
| `application` | `core`, `application` |
| `main` | tất cả module để compose |
| `__main__` | chỉ `main` |

Ý nghĩa thực tế:

- pipeline không import `SyntheticSource`, MindVision hoặc YOLO;
- sensing không import camera hoặc detector cụ thể;
- detector/tracker có thể thay thế mà không sửa event model;
- camera/video có thể thay thế mà không sửa sensing;
- module cụ thể chỉ gặp nhau ở composition root.

`tools/check_boundaries.py` kiểm tra import bằng AST, phát hiện package trùng, import
legacy, third-party chưa cho phép, chỉnh `sys.path`, dynamic import phổ biến và
chu trình import cục bộ.

## 7. Cấu hình runtime

Hiện chỉ có `configs/synthetic.yaml`:

```yaml
schema_version: 1
source:
  kind: synthetic
  width: 64
  height: 48
  pixel_format: bgr8
  frames: 10
  fps: 30.0
runtime:
  max_consecutive_timeouts: 3
logging:
  level: INFO
```

`fps` ở đây dùng để tạo source timestamp, không phải benchmark FPS và không ép
pipeline ngủ theo thời gian thực. Cấu hình MindVision, video, model, ROI, passage
line hoặc trap zone chưa tồn tại vì implementation tương ứng chưa tồn tại.

## 8. Kiểm thử

```text
tests/
├── conftest.py            Fixture frame/stamp dùng chung
├── test_contracts.py      Bất biến frame, geometry, timestamp và event scope
├── test_sensor.py         Event replay, conflict và count semantics
├── test_config.py         YAML an toàn và strict schema
├── test_pipeline.py       Lifecycle, timeout, fan-out, timeline và failure cleanup
├── test_architecture.py   Dependency boundary và import cycle
└── test_cli.py            CLI, JSON output và installed-package execution
```

Các test này xác nhận cấu trúc và hợp đồng phần mềm. Chúng không chứng minh độ
chính xác detector, tracking, passage count, trap outcome hoặc camera hardware.

## 9. Trạng thái triển khai

| Khả năng | Trạng thái |
|---|---|
| Package/CLI/configuration | Đã có |
| Core data contracts | Đã có |
| Synthetic source | Đã có |
| Pipeline lifecycle và validation | Đã có |
| Structured logging | Đã có |
| Event-based count projection | Đã có, nhận event đã xác nhận |
| MindVision acquisition | Chưa có |
| Offline video acquisition | Chưa có |
| Preprocessing thực | Chưa có |
| Detector thực | Chưa có |
| Tracker thực | Chưa có |
| Passage confirmation policy | Chưa có |
| Trap observation policy | Chưa có |
| Event correlation thực | Chưa có |
| GUI | Chưa có |
| Experiment/evaluation framework | Chưa có |

## 10. Các điểm cần review

1. Tên package `bowlfeeder` và việc tiếp tục dùng `src layout` có được giữ không?
2. Năm capability hiện tại có đúng với cách bạn muốn phát triển luận văn không?
3. `core` có nên giữ cả Protocol và scientific values, hay tách interface ra module
   riêng trong cùng package?
4. Pipeline đồng bộ hiện tại có phù hợp làm baseline offline trước khi thêm live
   scheduling/threading không?
5. Frame payload dùng immutable `bytes` có được chấp nhận cho giai đoạn đầu, dù
   phải copy dữ liệu trước khi xử lý bằng NumPy/OpenCV?
6. Quy ước timestamp nào camera MindVision thực tế cung cấp: device time hay chỉ
   host monotonic acquisition time?
7. Passage event cần scope theo boundary và direction như hiện tại hay cần thêm
   product lane, recipe hoặc inspection criterion?
8. Trap outcome cần các trạng thái nào ngoài passed/rejected/unresolved?
9. Artifact nào bắt buộc lưu cho từng experiment: input hash, source snapshot,
   config, model, raw events, annotated video và ground truth?
10. GUI sẽ chỉ presentation hay có nhu cầu calibration tool riêng với lifecycle
    độc lập?

## 11. Hướng mở rộng đề xuất

Thứ tự phù hợp với kiến trúc hiện tại:

1. triển khai và kiểm thử `VideoSource` để có pipeline offline tái lập;
2. xác lập timestamp/geometry contract bằng video và artifact thật;
3. triển khai `MindVisionSource` dựa trên tài liệu SDK chính thức và test hardware;
4. thêm preprocessing và detector adapter;
5. thêm tracker với evidence observed/predicted rõ ràng;
6. định nghĩa ground truth rồi phát triển passage policy;
7. phát triển trap observer và correlation độc lập;
8. bổ sung experiment manifest, evaluator và persistence;
9. chỉ sau đó thêm live scheduling và GUI.

Mỗi bước nên thêm implementation, cấu hình, test và tài liệu cùng lúc; không tạo
folder/file rỗng để mô phỏng một khả năng chưa tồn tại.

