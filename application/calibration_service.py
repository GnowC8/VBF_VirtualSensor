"""Calibration-tool support: raw camera preview + ROI/exposure calibration,
kept separate from the main camera_service/inference_service run loop so
calibration_page.py can preview without affecting the live pipeline state.

TODO: implement.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from application.config_service import ConfigService


class CalibrationService(QObject):
    preview_frame_ready = Signal(object)  # np.ndarray

    def __init__(self, config_service: ConfigService) -> None:
        super().__init__()
        self._config_service = config_service

    def start_preview(self) -> None:
        raise NotImplementedError("TODO: implement raw preview independent of main pipeline")

    def stop_preview(self) -> None:
        raise NotImplementedError("TODO: implement preview teardown")

    def test_on_sample(self, sample_path: str) -> None:
        raise NotImplementedError("TODO: run pipeline on a single sample frame/video for calibration")
