"""Video-file-backed CameraSource — no hardware required.

Used for offline algorithm validation (`tools/run_pipeline_offline.py`), unit
tests, and any development done without the physical MindVision camera
attached. Config-driven per `source.video_file.*` in config/settings.yaml.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from infrastructure.camera.base_camera import CameraSource


class VideoFileCamera(CameraSource):
    def __init__(self, path: Path, loop: bool = True, playback_fps: float | None = None) -> None:
        self._path = path
        self._loop = loop
        self._playback_fps = playback_fps
        self._capture: cv2.VideoCapture | None = None

    def open(self) -> None:
        self._capture = cv2.VideoCapture(str(self._path))
        if not self._capture.isOpened():
            raise FileNotFoundError(f"Cannot open video file: {self._path}")

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def read(self) -> np.ndarray | None:
        if self._capture is None:
            raise RuntimeError("Camera is not open — call open() first.")
        ok, frame = self._capture.read()
        if not ok and self._loop:
            self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self._capture.read()
        return frame if ok else None

    def set_exposure(self, exposure_ms: float) -> None:
        # Video files have no exposure control — no-op by design, not an error.
        pass

    def set_gain(self, gain: float) -> None:
        # Video files have no gain control — no-op by design, not an error.
        pass
