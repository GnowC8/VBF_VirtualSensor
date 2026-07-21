"""Real MindVision camera HAL — wraps the vendored `mvsdk` bindings.

This is the ONLY file (besides `vendor/mvsdk.py` itself) allowed to import
`vendor.mvsdk` — see PROJECT_SPEC.md rule 1 / HAL isolation constraint.
Config-driven per `camera.*` in config/settings.yaml (serial, resolution,
pixel_format, target_fps, trigger_mode are [RS]; exposure_ms/gain/auto_exposure
are [RT]).

TODO: implement using infrastructure/camera/vendor/mvsdk.py.
"""
from __future__ import annotations

import numpy as np

from infrastructure.camera.base_camera import CameraSource


class MindVisionCamera(CameraSource):
    def __init__(
        self,
        serial: str,
        resolution: tuple[int, int],
        pixel_format: str,
        target_fps: int,
        trigger_mode: str,
    ) -> None:
        self._serial = serial
        self._resolution = resolution
        self._pixel_format = pixel_format
        self._target_fps = target_fps
        self._trigger_mode = trigger_mode

    def open(self) -> None:
        raise NotImplementedError("TODO: call mvsdk.CameraInit / CameraPlay")

    def close(self) -> None:
        raise NotImplementedError("TODO: call mvsdk.CameraUnInit")

    def read(self) -> np.ndarray | None:
        raise NotImplementedError("TODO: call mvsdk.CameraGetImageBuffer + convert to BGR ndarray")

    def set_exposure(self, exposure_ms: float) -> None:
        raise NotImplementedError("TODO: call mvsdk.CameraSetExposureTime")

    def set_gain(self, gain: float) -> None:
        raise NotImplementedError("TODO: call mvsdk.CameraSetAnalogGain")
