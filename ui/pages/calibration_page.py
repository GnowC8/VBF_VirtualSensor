"""Calibration page: camera exposure/gain, ROI editor, test-on-sample.

Uses application/calibration_service.py (separate from the main run loop) so
calibration doesn't disturb the live pipeline.

TODO: implement ROI editing widget + preview wiring.
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class CalibrationPage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: start calibration_service preview")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: stop calibration_service preview")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: refresh ROI/exposure controls from config")
