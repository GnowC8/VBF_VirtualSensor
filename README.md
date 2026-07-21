# Bowl Feeder Vision Inspector — Virtual Sensor

Master's thesis project: a computer-vision virtual sensor that counts and
classifies the orientation of parts (screws/bolts) exiting a vibratory bowl
feeder. Desktop UI built with PySide6. Design source: [docs/design_spec_virtual_sensor.md](docs/design_spec_virtual_sensor.md).

## Project structure

```
bowlfeeder_vision_inspector/
  gui/                    PySide6 UI layer
    main_window.py        Main window: video view + stats panel + control panel
    app_state.py           3-axis state machine (Connect / Record / Run) + UI enable rules
    widgets/               video_view, control_panel, stats_panel
    dialogs/                camera_config_dialog, roi_config_dialog
  core/                    Threaded pipeline
    pipeline.py            Owns camera + the 3 worker threads, wires Qt signals
    capture_worker.py       Camera -> frame signal, runs from Connect to Disconnect
    inference_worker.py     Frame queue -> model -> result signal, runs while Run
    record_worker.py        Frame -> VideoWriter, fully independent thread
    queues.py               Bounded drop-oldest frame queue
  camera/                  Hardware abstraction layer (HAL)
    camera_interface.py     Abstract contract
    mock_camera.py          Synthetic frames, no hardware required
    mindvision_camera.py    Real HAL impl; only file allowed to import mvsdk
    camera_factory.py       source -> CameraInterface
    vendor/mvsdk.py         Vendored MindVision SDK bindings
  models/
    model_interface.py      ModelInterface contract + PlaceholderModel (random output)
    weights/                 Trained weights go here (git-ignored)
  utils/
    config_loader.py        YAML -> dict loader (pathlib-based)
    logger.py                UTF-8-safe console logger
config.yaml                 Single source of runtime config (camera/roi/inference/pipeline/recording)
main.py                     Entry point
```

This currently only scaffolds the architecture described in the design spec —
most logic (ROI mouse-drawing, camera config controls, real YOLO inference,
MindVision HAL body) is left as explicit `NotImplementedError`/placeholder
stubs and will be filled in per follow-up task.

## Design constraints

- No hardcoded tunable parameters — everything tunable lives in `config.yaml`.
- Fail-safe: any uncertain state (lost connection, unclear classification)
  defaults to the safest action.
- HAL separation: `mvsdk` is only ever imported inside `camera/mindvision_camera.py`
  and `camera/vendor/`.
- `pathlib.Path` everywhere, no hardcoded Windows paths — must also run on the
  Linux edge IPC.
- Everything must stay runnable against `MockCamera`, no physical camera required.

## Setup

Dev machine note: PyTorch has no CUDA wheels for very new Python releases —
this project's `.venv` must stay on **Python 3.13**.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```powershell
python main.py
```
