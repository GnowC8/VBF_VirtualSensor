"""Plain YAML loading, with no Qt/pydantic dependency.

Used by both `application/config_service.py` (which layers validation on top)
and by anything that needs to read config outside the 4-layer app — e.g.
`tools/run_pipeline_offline.py`, which must run without the GUI stack.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: Path) -> dict[str, Any]:
    """Read and parse a YAML file into a plain dict. Returns {} for an empty file."""
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}
