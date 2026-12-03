# Bowl Feeder Virtual Sensor

The current local Research Workbench supports Foundation and Data Acquisition:
Home Offline/Online, real MindVision Device discovery/configuration, shared viewer,
frame playback and extraction. See [workbench instructions](docs/workbench.md) for
commands, verified evidence and limitations. The official HUST logo is stored as a local asset.

```powershell
.\.venv\Scripts\python.exe -B -m bowlfeeder ui --port 8000 --reload
```

Stable mode omits `--reload`. Both use http://127.0.0.1:8000.
Existing data preparation remains at `/legacy#extract`.

The sections below document the historical Phase 1 foundation and its original
verification; their old not-implemented statements are superseded by workbench.md.

Research software foundation for **Output Part Counting and Mechanical Trap
Observation in a Vibratory Bowl Feeder Using Computer Vision**.

Phase 1 is a clean, independent modular monolith. The runnable demonstration
generates synthetic frames, passes immutable contracts through a synchronous
pipeline and reports zero detections/tracks/events. It tests integration only.
Offline video acquisition, YOLO, tracking, passage/trap inference, GUI,
throughput and scientific evaluation are not implemented.

Direct MindVision SDK acquisition and a camera preview command are now available.
See [camera instructions](docs/camera.md) for SDK setup and hardware-test status.

```powershell
.venv/Scripts/python.exe -m bowlfeeder camera --list
.venv/Scripts/python.exe -m bowlfeeder camera
```

## Setup

Python 3.11+ is required. 3.11 is the intended SDK compatibility target; initial
local verification uses 3.13.15 because 3.11 is not available. Hardware and SDK
compatibility are not established. Use the existing `.venv` for development and
running the project. On a fresh checkout only, create it once with
`python -m venv .venv`; do not recreate an existing environment.

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m bowlfeeder --version
.venv\Scripts\python.exe -m bowlfeeder validate-config configs/synthetic.yaml
.venv\Scripts\python.exe -m bowlfeeder run --config configs/synthetic.yaml
```

The installed `bowlfeeder` console command provides the same interface. Explicit
configuration paths are resolved against your current directory. All input keys
are required; unknown/duplicate keys, invalid types and unsupported sources fail.
`source.fps` defines synthetic source time, never processing speed or export FPS.
Runs generate independent run/session IDs. JSON summary goes to stdout; structured
JSON logs go to stderr. No run artifact is written unless you explicitly redirect it.

## Structure

```text
src/bowlfeeder/
  core/          immutable frame/detection/track/event models and Protocol interfaces
  acquisition/   synthetic and direct MindVision SDK FrameSource
  vision/        identity preprocessing and explicitly empty smoke components
  sensing/       disabled observers/correlator and idempotent passage-event projection
  application/   injected pipeline, YAML configuration and structured event sink
  main.py        CLI and sole composition root
configs/         validated synthetic example
experiments/     research conventions, not a second processing implementation
tests/           contracts, event identity, lifecycle, configuration and architecture tests
tools/           static boundary/cycle checker
docs/architecture/ design, cleanup and migration evidence
```

Both trap and passage observers receive the same immutable tracking snapshot and
own independent state. Only confirmed passage events contribute to counts.
Unknown predictions remain Unknown; missing observations never prove rejection.

The target architecture names additional feature files as future examples. We
do not create empty MindVision/video, frame-buffer or algorithm placeholders.
The first real adapter must implement `FrameSource` without changing the pipeline.
MindVision must use the official `mvsdk` API, own/copy buffer data and be verified
on hardware after inspecting local SDK documentation. The camera command loads the official binding from an explicit external SDK path.
See `docs/camera.md` for the local SDK location and current verification status.

## Verification

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe tools/check_boundaries.py
.venv\Scripts\python.exe -m build --wheel --no-isolation
```

The Phase 1 wheel was also exercised outside the source tree in a clean
environment. Its temporary environment has since been removed; `.venv` is the
sole active project environment. See [migration report](docs/architecture/migration_report.md)
for executed commands, results, backup location and limitations. No installation
uses `PYTHONPATH` or inserts `src` into `sys.path`.

Start reading with [architecture overview](docs/architecture/architecture_overview.md),
[dependency rules](docs/architecture/dependency_rules.md) and
[module contracts](docs/architecture/module_contracts.md). For a single review
document covering the repository tree, package modules, data flow, current status
and open design questions, read
[system architecture review](docs/architecture/system_architecture_review.md).
