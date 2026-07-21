"""Per-frame pipeline output.

Produced by `application/inference_service.py` from a `core/` pipeline run and
broadcast via its `result_ready` Signal. This module itself has no Qt/numpy-UI
dependency beyond the array type, so it stays importable from plain scripts
(`tools/run_pipeline_offline.py`) and tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class TrackedDetection:
    track_id: int
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float
    class_id: int
    orientation: str | None
    velocity: tuple[float, float] | None


@dataclass
class CountEvent:
    track_id: int
    orientation: str
    timestamp_s: float


@dataclass
class PipelineResult:
    annotated_frame: np.ndarray
    tracks: list[TrackedDetection] = field(default_factory=list)
    total_count: int = 0
    count_by_orientation: dict[str, int] = field(default_factory=dict)
    new_events: list[CountEvent] = field(default_factory=list)
    camera_fps: float = 0.0
    model_fps: float = 0.0
