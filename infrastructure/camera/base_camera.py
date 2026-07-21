"""Abstract camera source contract.

Both the real MindVision HAL (`mindvision_camera.py`) and the offline
`video_file_camera.py` implement this interface, so `application/camera_service.py`
(and anything under test, e.g. `tools/run_pipeline_offline.py`) can depend on
`CameraSource` alone and never on a concrete camera implementation.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class CameraSource(ABC):
    @abstractmethod
    def open(self) -> None:
        """Acquire the underlying device/file handle."""

    @abstractmethod
    def close(self) -> None:
        """Release the underlying device/file handle."""

    @abstractmethod
    def read(self) -> np.ndarray | None:
        """Return the next BGR frame, or None if no frame is currently available."""

    @abstractmethod
    def set_exposure(self, exposure_ms: float) -> None:
        """Set exposure time in milliseconds."""

    @abstractmethod
    def set_gain(self, gain: float) -> None:
        """Set analog/digital gain."""
