"""Main window: Sidebar + QStackedWidget. Switching page changes the stacked
index only (pages keep their state, they are never destroyed/recreated) and
calls the outgoing page's on_leave() then the incoming page's on_enter().

TODO: implement page registration/switching once ui/navigation/sidebar.py and
the ui/pages/*.py bodies are implemented — this file currently stubs
construction because Sidebar()/pages raise NotImplementedError, per the
staged scaffold in PROJECT_SPEC.md section 5 (all of ui/ is stubbed for now).
"""
from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QStackedWidget

from application.config_service import ConfigService
from ui.navigation.sidebar import Sidebar
from ui.pages.base_page import BasePage


class MainWindow(QMainWindow):
    def __init__(self, config_service: ConfigService) -> None:
        super().__init__()
        self._config_service = config_service
        self._pages: dict[str, BasePage] = {}
        self._stacked_widget = QStackedWidget()
        raise NotImplementedError(
            "TODO: build Sidebar + register pages, wire page_selected -> _switch_to"
        )

    def _switch_to(self, page_name: str) -> None:
        raise NotImplementedError("TODO: call on_leave() on current page, on_enter() on target page")
