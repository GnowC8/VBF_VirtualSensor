# Dependency rules

The package is organized by capability, with inward interfaces in `core`.

| Importing area | Allowed internal dependencies |
|---|---|
| `core` | `core` only |
| `acquisition` | `core`, `acquisition` |
| `vision` | `core`, `vision` |
| `sensing` | `core`, `sensing` |
| `application` | `core`, `application` |
| `main` | All areas; sole concrete composition boundary |
| `__main__` | `main` only |

Camera update: `application.camera_preview` may lazily import `cv2` and `numpy`
for display only (the `camera` optional extra). `acquisition.mindvision` explicitly
loads a user-specified official SDK binding file without modifying `sys.path`.
The CLI composes this source for preview; see `docs/camera.md` for usage.

Core is standard library only. The synthetic baseline permits only PyYAML as an external runtime
import, confined to `application.runtime`. Future SDK/OpenCV/model dependencies
require explicit optional extras and checker-rule updates for the relevant adapter;
they must not enter core or orchestration imports. A detector replacement must
not change tracking or sensing contracts.

Package initializers contain documentation only. Importing modules must not read
configuration, allocate devices, load models, start threads or write artifacts.
Configuration is loaded explicitly by CLI; handlers are also created there.

There is one runtime namespace, `bowlfeeder`. Legacy top-level imports and
`bowlvision` imports are forbidden, including type-only and relative imports.
Do not alter `sys.path`, set `PYTHONPATH`, hide imports behind `eval`/`exec`, or use
dynamic imports to bypass these boundaries. No circular local imports are allowed.

`tools/check_boundaries.py` parses imports and resolves relative imports, checks
ownership/third-party imports, documentation-only package initializers and common
dynamic/path bypasses, then detects local import cycles. Tests include forbidden
imports, valid relative imports and an actual cyclic fixture. Static analysis
does not prove arbitrary dynamic behavior or thread/resource safety.

Tests can compose concrete components and inject protocol-compatible doubles.
They import an installed package. Never make packaging tests pass by modifying
the import path. Validate a wheel outside the repository as well as editable use.

Changes to interface ownership require corresponding contracts, checker/tests
and architecture rationale updates. Do not add an empty adapter or framework
merely to match a proposed tree.
