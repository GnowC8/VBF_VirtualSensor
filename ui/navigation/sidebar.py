"""Sidebar navigation widget: one entry per page, emits a signal on selection.

TODO: implement layout + styling (config: ui.theme / ui.qss_path).
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget


class Sidebar(QWidget):
    page_selected = Signal(str)  # page name, e.g. "live", "calibration", ...

    def __init__(self, page_names: list[str]) -> None:
        super().__init__()
        self._page_names = page_names
        raise NotImplementedError("TODO: build sidebar entries for page_names")
