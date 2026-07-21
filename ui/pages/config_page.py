"""Config page: edit + save settings, distinguishing [RT] fields (applied
immediately via application/config_service.py) from [RS] fields (require a
pipeline restart — see application/config_service.py RESTART_REQUIRED_FIELDS).

TODO: implement form widgets bound to ConfigService.get()/update().
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class ConfigPage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: populate form from config_service.settings")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: no-op or warn about unsaved changes")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: re-populate form after external config_changed signal")
