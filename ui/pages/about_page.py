"""About page: app name/version (config: app.name/app.version), thesis info.

TODO: implement static layout.
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class AboutPage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: display app.name/app.version from config")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: no-op")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: no-op")
