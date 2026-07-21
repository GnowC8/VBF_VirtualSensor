"""Model manager page: load/benchmark YOLO weight files.

TODO: implement weight file picker + benchmark run using
infrastructure/inference/yolo_engine.py.
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class ModelManagerPage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: list available weights under models/")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: no-op")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: refresh weight list/benchmark results")
