"""Ultralytics YOLO wrapper: load weights, predict, measure inference time.

Config-driven per `model.*` in config/settings.yaml (weights_path, device,
imgsz, half_precision are [RS]; conf_threshold/iou_threshold are [RT] but
applied at the `core/postfilter.py` stage, not here — this module returns raw
detections only).

TODO: implement using ultralytics.YOLO.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from core.postfilter import RawDetection


class YoloEngine:
    def __init__(self, weights_path: Path, device: str, imgsz: int, half_precision: bool) -> None:
        self._weights_path = weights_path
        self._device = device
        self._imgsz = imgsz
        self._half_precision = half_precision
        self._last_inference_ms: float = 0.0

    def load(self) -> None:
        raise NotImplementedError("TODO: ultralytics.YOLO(weights_path) -> model.to(device)")

    def predict(self, frame: np.ndarray) -> list[RawDetection]:
        """Run inference on a single BGR frame. Updates last_inference_ms as a
        side effect so application/inference_service.py can report model_fps.
        """
        raise NotImplementedError("TODO: implement predict() with timing")

    @property
    def last_inference_ms(self) -> float:
        return self._last_inference_ms
