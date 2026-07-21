"""Interface every page in ui/pages/ implements. main_window.py calls these
lifecycle hooks when switching QStackedWidget index instead of destroying and
recreating pages, so page state survives navigation.
"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget


class BasePage(QWidget):
    """Interface, not ABC — QWidget's Shiboken metaclass conflicts with ABCMeta.
    Subclasses must override all three methods; base versions raise so a
    missed override fails loudly instead of silently doing nothing.
    """

    def on_enter(self) -> None:
        """Called when this page becomes the visible page."""
        raise NotImplementedError

    def on_leave(self) -> None:
        """Called when navigating away from this page."""
        raise NotImplementedError

    def refresh(self) -> None:
        """Re-pull any state this page displays (e.g. after a config change)."""
        raise NotImplementedError
