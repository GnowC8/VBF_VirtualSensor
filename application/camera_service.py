"""Singleton owner of the camera handle — the only place that talks to a
CameraSource directly. Runs capture in a QThread and broadcasts frames via
Signal; every page/consumer subscribes rather than touching the camera.

TODO: implement using infrastructure/camera/camera_factory-style selection
between MindVisionCamera and VideoFileCamera based on config: source.mode,
and application/config_service.py for all parameters.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from application.config_service import ConfigService
from infrastructure.camera.base_camera import CameraSource


class CameraService(QObject):
    frame_ready = Signal(np.ndarray)

    _instance: "CameraService | None" = None

    def __init__(self, config_service: ConfigService) -> None:
        super().__init__()
        self._config_service = config_service
        self._camera: CameraSource | None = None
        self._thread: QThread | None = None

    @classmethod
    def instance(cls, config_service: ConfigService | None = None) -> "CameraService":
        if cls._instance is None:
            if config_service is None:
                raise ValueError("config_service is required on first instance() call")
            cls._instance = cls(config_service)
        return cls._instance

    def start(self) -> None:
        raise NotImplementedError("TODO: build CameraSource per source.mode, start capture thread")

    def stop(self) -> None:
        raise NotImplementedError("TODO: stop capture thread, close camera")
