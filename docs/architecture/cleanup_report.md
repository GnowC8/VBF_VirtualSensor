# Repository cleanup report

## Authority and baseline

The user-supplied **TASK: CLEAN REBUILD — BOWL FEEDER VIRTUAL SENSOR** replaces
the former legacy-preservation and `bowlvision` strategy. This is Phase 1 only.
The initial working tree was already dirty and many tracked files were deleted.
Those deletions must not be misreported as changes made by this rebuild.
No root AGENTS.md or architecture documents existed at inspection time.

- Baseline commit: `039351961fab744dd06a1536d005d3a634e03f58`.
- Original branch: `architecture/bowlvision-foundation`.
- Rebuild branch: `rebuild/bowlfeeder-phase1-20261109`.
- Verified backup: `C:\Users\trand\AppData\Local\Temp\bowlfeeder-clean-rebuild-lly3xdu0`.
- Backup contains 66 existing files outside `.git` and `.venv`, including ignored
  caches, plus original HEAD versions of tracked files, staged/unstaged binary
  patches, status, ignored/tracked inventories and a SHA-256 manifest.
- Each copied working file was read back and compared by SHA-256. `.git` and
  `.venv` remain in place and were not copied. The backup is temporary storage;
  move it to durable storage before relying on it long term.

## Existing structure and classification

| Existing path | Classification | Evidence and action |
|---|---|---|
| `.git/` | KEEP | History, index and user state; only create the requested branch. No commits or resets. |
| `.venv/` | KEEP | Existing Python 3.13 environment, 33,164 files; do not modify it. |
| `dataset/`, `models/`, `samples/`, `output/` | KEEP | Present but contain no files at inspection. Never delete them or claim data was recovered. |
| `experiments/`, `configs/` | KEEP / REBUILD | Empty at inspection; preserve future research artifacts; add only foundation documentation/config. |
| `docs/` | KEEP / REBUILD | Empty at inspection; historical documents already absent. Add current architecture docs. |
| `note.text` | REVIEW / KEEP | Personal environment notes. Retain unchanged. |
| `.vscode/` | REBUILD | Keep extensions; update stale interpreter/launch configuration for installed package. |
| `main.py` | REMOVE | Old Qt launcher imports deleted application modules. Use the installed `bowlfeeder` command. |
| `ui/` | REMOVE | 31 remaining GUI/cache files; depends on deleted services; GUI is outside Phase 1. |
| `utils/` | REMOVE | 10 helper/cache files; obsolete global config, queue and old-venv guard. |
| `tools/read_camera.py`, `tools/__init__.py` and old caches | REMOVE | Preview loads a now-absent vendor binding via a hardcoded legacy layout. No current camera path is usable. |
| `application/`, `core/`, `infrastructure/` | REMOVE if empty | Existing source files already deleted by user; no restoration or migration. |
| `src/` | REBUILD | Empty; create only `bowlfeeder`, no duplicate `bowlvision` package. |
| `pyproject.toml`, `requirements.txt`, `.gitignore` | REBUILD | Stale package, absent readme/tests and unrelated heavy dependencies. |
| `.pytest_cache/`, `__pycache__/`, legacy `*.pyc` | REMOVE | Generated caches, backed up; not scientific data. |

## Conflicts, dependency problems and deletion risks

The old root main imports nonexistent `application.calibration_service` and
`application.config_service`. Remaining UI modules reference the same missing
services. The camera utility points at missing `infrastructure/camera/vendor/mvsdk.py`.
The old pyproject targets `bowlvision` and nonexistent docs/tests. The old
requirements mix YOLO, GUI and tracking dependencies into all installations.
VS Code launches a deleted script and selects the preserved legacy environment.

Removing UI/tools/utils discards uncommitted edits and an untracked camera
utility from the active workspace. Their exact bytes are in the verified backup;
HEAD and patches preserve earlier tracked states. No algorithm is ported from
them. Personal notes, research directories and the legacy environment stay.
Calibration records and research results were not found; their prior existence
cannot be inferred from empty directories. No REVIEW item is deleted.

## Execution record

The first broad recursive cleanup attempt in the earlier conversation was
rejected by automatic approval review and made no changes. This task now gives
explicit cleanup authority, supplies classification and requires a verified backup.
Actual removals and verification results are recorded in `migration_report.md`.
