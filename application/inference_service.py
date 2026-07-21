"""Subscribes to camera_service frames, runs the core/ pipeline in its own
thread, and broadcasts PipelineResult via Signal.

TODO: implement using infrastructure/inference/yolo_engine.py +
core/{preprocessing,postfilter,tracker,orientation_classifier,counter}.py,
wired together per docs/algorithm.md.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal

from application.camera_service import CameraService
from application.config_service import ConfigService
from core.pipeline_result import PipelineResult


class InferenceService(QObject):
    result_ready = Signal(PipelineResult)

    _instance: "InferenceService | None" = None

    def __init__(self, config_service: ConfigService, camera_service: CameraService) -> None:
        super().__init__()
        self._config_service = config_service
        self._camera_service = camera_service
        self._thread: QThread | None = None

    @classmethod
    def instance(
        cls,
        config_service: ConfigService | None = None,
        camera_service: CameraService | None = None,
    ) -> "InferenceService":
        if cls._instance is None:
            if config_service is None or camera_service is None:
                raise ValueError("config_service and camera_service are required on first instance() call")
            cls._instance = cls(config_service, camera_service)
        return cls._instance

    def start(self) -> None:
        raise NotImplementedError("TODO: build core/ pipeline objects, start inference thread")

    def stop(self) -> None:
        raise NotImplementedError("TODO: stop inference thread")
