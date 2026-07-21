"""Filter raw YOLO detections: confidence threshold, NMS, ROI exclusion.

TODO: depends on the letterbox convention decided in preprocessing.py to
correctly map boxes back to un-letterboxed frame coordinates before applying
the ROI filter.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class RawDetection:
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float
    class_id: int


def filter_by_confidence(
    detections: list[RawDetection], conf_threshold: float
) -> list[RawDetection]:
    """Drop detections below conf_threshold (config: model.conf_threshold)."""
    raise NotImplementedError("TODO: implement confidence filtering")


def apply_nms(
    detections: list[RawDetection], iou_threshold: float
) -> list[RawDetection]:
    """Non-max suppression (config: model.iou_threshold)."""
    raise NotImplementedError("TODO: implement NMS")


def filter_by_roi(
    detections: list[RawDetection], roi: tuple[float, float, float, float]
) -> list[RawDetection]:
    """Drop detections whose center falls outside the normalized 0..1 ROI."""
    raise NotImplementedError("TODO: implement ROI filtering")
