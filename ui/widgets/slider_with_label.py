"""Slider with a live-updating numeric label, used for RT-tunable parameters
(e.g. exposure_ms, conf_threshold) on config_page.py / calibration_page.py.

TODO: implement layout + value formatting (int vs float step size).
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget


class SliderWithLabel(QWidget):
    value_changed = Signal(float)

    def __init__(self, label: str, min_value: float, max_value: float, step: float) -> None:
        super().__init__()
        self._label = label
        self._min_value = min_value
        self._max_value = max_value
        self._step = step
        raise NotImplementedError("TODO: build QSlider + QLabel layout")

    def set_value(self, value: float) -> None:
        raise NotImplementedError("TODO: update slider position + label text")
