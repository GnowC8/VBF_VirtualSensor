# Bowl Feeder Virtual Sensor

Master's thesis project: a virtual sensor for counting and orientation-classifying
2-headed screws on a vibratory bowl feeder track, using computer vision (a
pre-trained YOLO model) on live/recorded video from an industrial MindVision
camera, with air-nozzle rejection of wrongly oriented parts driven through a PLC.

Full requirements and rationale live in [PROJECT_SPEC.md](PROJECT_SPEC.md).

## Architecture

Strict 4-layer, one-directional dependency chain:

```
ui/             PySide6 desktop UI. Display only, receives data via Qt Signal.
application/    Service singletons (camera/inference/config), broadcast Signal.
core/           Counting/tracking/orientation algorithms. Independent of GUI + hardware.
infrastructure/ Camera SDK, YOLO engine, storage/logging.
```

Invariants:

- `core/` never imports PySide6 or anything from `ui/` — it must run and be
  testable standalone via a plain script against sample video.
- Camera and YOLO model each have exactly one owner: the corresponding service
  singleton in `application/`. Everything else subscribes to Qt signals.
- No hardcoded parameters — thresholds, ROI, exposure, paths, etc. all come from
  `config/settings.yaml` via `application/config_service.py`.
- Geometry is normalized to 0..1 along the motion axis, not raw pixels.

## Directory layout

```
config/           settings.yaml (single source of truth)
core/             preprocessing, postfilter, orientation, tracker, kalman, counter, zone_manager
infrastructure/   camera/ (MindVision HAL + video-file source), inference/ (YOLO engine), storage/
application/      config_service, camera_service, inference_service, calibration_service
ui/               main_window, navigation/, pages/, widgets/, theme/
utils/            config_loader, thread_safe_queue
tools/            run_pipeline_offline.py - headless accuracy/latency evaluation
tests/            unit tests for core/ modules
```

## Setup

Requires Python 3.13 (the pinned CUDA-enabled PyTorch/onnxruntime-gpu wheels used
by `ultralytics` have no Python 3.14 build yet, so the `.venv` must stay on 3.13).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Running

```powershell
# Full GUI app
python main.py

# Headless pipeline on sample video (no GUI) - the main evaluation tool for the thesis
python tools\run_pipeline_offline.py --video data\samples\track_01.mp4
```

## Testing

```powershell
pytest
```

`core/` modules are designed to run and be tested without any GUI or physical
camera — `infrastructure/camera/video_file_camera.py` substitutes for the real
MindVision camera in tests and offline evaluation.

## Status

Scaffolding in progress per `PROJECT_SPEC.md` section 5: config loading/validation,
zone/line geometry, and the video-file camera source are implemented; the
tracking/orientation/counting algorithms, the real MindVision HAL, the YOLO
engine wrapper, and the UI pages are stubs (`NotImplementedError`/TODO) pending
further implementation.
