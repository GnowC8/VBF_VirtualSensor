# Phase 1 clean-rebuild migration report

Date: 2026-11-09. This report covers the current filesystem, not an invented
committed baseline. No commit was created and nothing was staged.

## Current environment: original .venv only

After Phase 1 verification, the user explicitly requested removing `.venv-dev`
and `.venv-wheel` and using the original `.venv` exclusively. Both generated
environments were removed after checking their resolved repository-local paths,
virtual-environment markers and absence of links. The original `.venv` was not
deleted or recreated. The package, ruff and build tooling were installed there;
existing runtime libraries were retained. VS Code, README and AGENTS now select
`.venv`; extra-environment exclusions were removed from current configuration.

Executed with the original `.venv\Scripts\python.exe`:

- `-m pip install -e '.[dev]' --no-build-isolation`: installed successfully.
- `-m pytest -q`: **46 passed**.
- `-m bowlfeeder run --config configs/synthetic.yaml`: 10 frames, no timeouts,
  sequence gaps or fabricated counts.
- `-m pip check`: no broken requirements.

The sections below are the historical Phase 1 record. Statements that `.venv`
was unchanged and commands using the two auxiliary environments describe that
earlier verification only. The recorded wheel test remains valid; its temporary
environment has been removed and should not be recreated for routine checks.

## Safety and preservation

- Starting HEAD remains `039351961fab744dd06a1536d005d3a634e03f58`.
- Original branch: `architecture/bowlvision-foundation`.
- Active dedicated branch: `rebuild/bowlfeeder-phase1-20261109`.
- Root AGENTS.md and old architecture docs were absent; the user-supplied clean
  rebuild task supplies the new authority. New AGENTS.md captures that scope.
- External backup: `C:\Users\trand\AppData\Local\Temp\bowlfeeder-clean-rebuild-lly3xdu0`.
  `manifest.json` records 66 initial working files and their SHA-256 hashes.
  All copies were read back and hashed before cleanup, then all 66 hashes were
  reverified after implementation. Owner account `trand` has read access.
- Backup also contains `tracked-head/`, original status/HEAD, staged/unstaged
  binary patches, tracked-file and ignored-file inventories. `.git` and `.venv`
  remain in place. This backup is temporary, not a permanent archival service.
- `dataset`, `models`, `samples`, `output` remain present and empty as at task
  start. No research data, videos, model weights, calibration records or results
  existed in those directories to migrate. Nothing was restored from history.
- `.venv` is untouched: 33,164 before/after records match by full path, byte length
  and UTC last-write time. This is metadata evidence, not a content hash of all
  6.4 GB of installed dependencies. Personal `note.text` and editor extensions
  match their original SHA-256 values. REVIEW notes were not deleted.
- Sibling directories were neither inspected nor changed. The only intentional
  external write was the required verified backup; normal tooling may use its
  cache/temp locations. Wheel verification used an external working directory
  but its environment and installation are inside the repository.

## Cleanup performed

Removed **59 individually verified obsolete files**, including the old root
`main.py`, remaining `ui/` and `utils/` source/theme files, the untracked
`tools/read_camera.py`, its old package initializer and generated caches.
The exhaustive list is [removed_files.json](removed_files.json). Newly generated
pytest/ruff caches may reuse ignored cache paths and are not old research data.
Empty legacy `application/`, `core/`, `infrastructure/`, `ui/`, `utils/` directories
were removed after checking that they contained nothing else. `tools/` now holds
only the new checker. No duplicate runtime source package remains.

Before this task, 36 tracked files were already deleted, including most
application/core/infrastructure source, old tests, README and old documentation.
Git's final deletion list therefore includes user deletions, not just our 59
cleanup removals. The initial backup status distinguishes them. Rebuilt README
and replacement tests contain new content, not restored legacy implementations.

An earlier broad deletion request was rejected by automatic approval review
before this explicit task. The approved task then supplied cleanup authority,
classification and verified backup evidence. Cleanup used exact file paths,
verified both source/backup hashes and stayed inside the repository. Seven old
bytecode files required elevated Windows access; they were subsequently removed
with the same hash checks. No cleanup remains blocked.

## New and replaced files

```text
AGENTS.md
README.md
pyproject.toml                         replaced old bowlvision packaging
requirements.txt                      delegates to pyproject.toml
.gitignore                            adds new environment/build/cache exclusions
.vscode/settings.json                 selects the new development environment
.vscode/launch.json                    launches installed module and validates YAML
configs/synthetic.yaml
experiments/README.md
src/bowlfeeder/__init__.py
src/bowlfeeder/__main__.py
src/bowlfeeder/py.typed
src/bowlfeeder/main.py
src/bowlfeeder/core/__init__.py
src/bowlfeeder/core/models.py
src/bowlfeeder/core/events.py
src/bowlfeeder/core/interfaces.py
src/bowlfeeder/acquisition/__init__.py
src/bowlfeeder/acquisition/synthetic.py
src/bowlfeeder/vision/__init__.py
src/bowlfeeder/vision/smoke.py
src/bowlfeeder/sensing/__init__.py
src/bowlfeeder/sensing/smoke.py
src/bowlfeeder/sensing/virtual_sensor.py
src/bowlfeeder/application/__init__.py
src/bowlfeeder/application/pipeline.py
src/bowlfeeder/application/runtime.py
src/bowlfeeder/application/recorder.py
tests/conftest.py
tests/test_contracts.py
tests/test_sensor.py
tests/test_config.py
tests/test_pipeline.py
tests/test_architecture.py
tests/test_cli.py
tools/check_boundaries.py
docs/architecture/architecture_overview.md
docs/architecture/dependency_rules.md
docs/architecture/module_contracts.md
docs/architecture/cleanup_report.md
docs/architecture/removed_files.json
docs/architecture/migration_report.md
```

Local generated items are ignored: `.venv-dev`, `.venv-wheel`, `build`, `dist`,
`src/bowlfeeder.egg-info`, pytest/ruff caches and bytecode. They are validation
artifacts, not new runtime source or scientific outputs.

## Architectural decisions

1. One `bowlfeeder` package; no legacy imports, aliases or compatibility launchers.
2. Standard-library core facts/protocols; capability modules depend inward.
   The pipeline imports core interfaces only. Main is the sole composition root.
3. Immutable owned image bytes with explicit pixels, geometry history and source
   timing. No SDK-owned pointer/view can escape through the current frame contract.
4. Independent trap and passage observers receive the exact same tracking object.
5. Only supplied confirmed passage events count, including Unknown. Run-scoped
   event replay is idempotent; conflicting identity is rejected atomically.
6. Synthetic acquisition, identity preprocessing, empty vision and disabled
   observers provide a runnable foundation without fabricating scientific behavior.
7. Explicit safe/strict YAML and JSON diagnostics; no hidden config singleton,
   heavy runtime dependencies, framework/plugin abstraction or import-time I/O.
8. Source lifecycle is exception-safe; timeout and EOF are distinct. Each pipeline
   instance owns fresh state and is single-use. It is not an indefinite live runtime.

## Executed commands and results

Commands ran from the repository unless stated otherwise. Python executable:
`.venv-dev\Scripts\python.exe`, version **3.13.15**. Installed tooling:
pytest 9.2.0, ruff 0.17.4, build 1.6.1, setuptools 84.2.1, PyYAML 6.0.3.

| Command/check | Actual result |
|---|---|
| `git status --porcelain=v1`, `git rev-parse HEAD`, `git branch --show-current`, file/import/size inventory | Initial state and conflicts recorded before edits. |
| SHA-256 copy/readback of 66 files; HEAD source and Git patches saved | Passed before cleanup; all 66 backup file hashes reverified afterwards. |
| `git switch -c rebuild/bowlfeeder-phase1-20261109` | Passed with elevated access after sandbox could not write refs. |
| `python -m venv .venv-dev` | Created separate environment; preserved `.venv`. |
| `.venv-dev\Scripts\python.exe -m pip install 'setuptools>=78.1' build 'pytest>=8,<10' 'ruff>=0.11,<1' 'PyYAML>=6,<7'` | Installed development/build tooling. |
| `.venv-dev\Scripts\python.exe -m pip install -e '.[dev]' --no-build-isolation` | Editable package installed successfully. |
| `.venv-dev\Scripts\python.exe -m pip install -e '.[dev]' --no-deps --no-build-isolation` | Refreshed final editable metadata after completing README and the verified pipeline. |
| `.venv-dev\Scripts\python.exe -m pytest -q` | **46 passed**; includes source cleanup on partial-open/read/stage errors, timeout vs EOF, same observer snapshot, correlation before count projection, invalid correlation rejection, sequence/geometry contracts, event replay/conflicts, invalid YAML and installed CLI from outside the tree. |
| `.venv-dev\Scripts\python.exe -m ruff check .` | Passed after fixing import order and using Python-3.11 StrEnum. |
| `.venv-dev\Scripts\python.exe -m ruff format --check .` | Passed after formatting. Formatter atomic writes needed elevated Windows access for some source files. |
| `.venv-dev\Scripts\python.exe tools/check_boundaries.py` | Dependency boundaries and local import cycles: OK. |
| `.venv-dev\Scripts\python.exe -m bowlfeeder --version` | `0.1.0`. |
| `.venv-dev\Scripts\python.exe -m bowlfeeder validate-config configs/synthetic.yaml` | Valid; explicit 64x48 BGR8, 10 frames, synthetic 30 Hz timeline. |
| `.venv-dev\Scripts\python.exe -m bowlfeeder run --config configs/synthetic.yaml` | 10 frames, 0 timeouts/gaps, 0 counts; structured start log and summary emitted. |
| `.venv-dev\Scripts\python.exe -m pip check` | No broken requirements. |
| `.venv-dev\Scripts\python.exe -m build --wheel --no-isolation` | Passed with elevated access after sandbox metadata-write failure. Produced `dist/bowlfeeder-0.1.0-py3-none-any.whl`. |
| `python -m venv .venv-wheel` | Created clean wheel-verification environment. |
| `.venv-wheel\Scripts\python.exe -m pip install dist/bowlfeeder-0.1.0-py3-none-any.whl` | Passed with elevated read access after a sandbox permission failure. Installed only bowlfeeder and its PyYAML runtime dependency. |
| `.venv-wheel\Scripts\python.exe -m pip install --force-reinstall --no-deps dist/bowlfeeder-0.1.0-py3-none-any.whl` | Reinstalled the final wheel after the correlation-order tests; repeated isolated imports and 10-frame smoke run passed. |
| `.venv-wheel\Scripts\python.exe -m pip check` | No broken requirements. |
| Wheel ZIP inspection | 24 entries: only bowlfeeder plus distribution metadata, including `py.typed`. |
| Isolated wheel imports from `%TEMP%` using absolute `.venv-wheel` interpreter and `-I` | Package loaded from `site-packages`; all 17 submodules imported. No cv2/numpy/torch/PySide6/mvsdk/bowlvision installed. |
| Same isolated interpreter, `-I -m bowlfeeder --version` and `run --config <absolute configs/synthetic.yaml>` from `%TEMP%` | `0.1.0`; 10 frames, zero counts; no repository import-path override. |
| `ast.parse(..., feature_version=(3, 11))` on all runtime source | Python 3.11 syntax accepted; this is not a Python 3.11 runtime test. |
| `.venv` before/after metadata comparison; notes/editor extension SHA-256 comparison | All 33,164 environment records match; preserved notes/extensions match hashes. |
| `git status --short`, `git status --ignored --short`, `git diff --check`, `git diff --cached --stat` | Expected source/docs/config changes and removals only; generated environments/build/cache ignored; no whitespace errors; index unchanged. |

Wheel SHA-256: `af8f3ff180cd9554a11e2695ccdaaaf14b565343acd1f941d7ec5d1cfb1186a6`.
The recorded wheel contains the verified Phase 1 runtime; documentation reports
are kept in the repository and are not separate installed Python packages.

For reproducible outside-tree checks, resolve paths before changing directory:

```powershell
$wheelPython = (Resolve-Path .venv-wheel/Scripts/python.exe).Path
$smokeConfig = (Resolve-Path configs/synthetic.yaml).Path
Push-Location $env:TEMP
try {
    & $wheelPython -I -m bowlfeeder --version
    & $wheelPython -I -m bowlfeeder run --config $smokeConfig
} finally { Pop-Location }
```

## Limits and checks not executed

Python 3.11 runtime, actual MindVision device/SDK/DLL, live video acquisition,
video timestamp accuracy, YOLO/classical vision, tracking, scientific passage
confirmation, mechanical trap efficacy, GUI and experiment evaluation were not
implemented or tested. The legacy suite was already absent and is not run against
the discarded architecture. No training, camera access or historical output run
was performed. No accuracy/latency/FPS benchmark or hardware readiness is claimed.

The synthetic run validates plumbing, not scientific correctness. Event history
and deduplication are in-memory and run-local. Sink/projection writes are not
transactional. Backpressure, long-running cancellation, durable replay, exact
dependency locking and recoverable experiment snapshots require future work.
The Windows permission differences required elevated build/format operations;
there is no runtime dependency on elevation or on the backup path.

## Recommended Phase 2 sequence

1. Obtain the official local MindVision SDK docs/binding and verify 3.11/device
   compatibility. Implement/test one SDK FrameSource with explicit timestamp
   basis, owned BGR/MONO data, error codes and exception-safe cleanup. Report
   hardware verification separately. Do not restore or import legacy adapters.
2. Add a real offline source with declared PTS/VFR semantics; compare common
   frame contracts, lifecycle, gaps and reproducible replay with recorded input.
3. Add a detector adapter and independently evaluated tracker behind core
   interfaces. Define class mapping and observed/predicted evidence explicitly.
4. Version and independently validate passage and trap observation policies on
   the same annotated tracking timeline. Keep correlation and counting separate.
5. Add immutable experiment manifests, independent ground truth/matching and
   separate detection/tracking/passage/trap metrics before reporting accuracy.
