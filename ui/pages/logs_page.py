"""Logs page: view event history, trigger export.

TODO: implement table view over infrastructure/storage/event_logger.py output
and export via infrastructure/storage/exporter.py.
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class LogsPage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: load event log into table view")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: no-op")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: reload event log")
