"""Live view: video + detection/tracking overlay + real-time counts.

Subscribes to application/inference_service.py's result_ready signal; never
calls camera or model code directly (see PROJECT_SPEC.md rule 2).

TODO: implement layout (ui/widgets/video_view.py + count labels) and signal wiring.
"""
from __future__ import annotations

from ui.pages.base_page import BasePage


class LivePage(BasePage):
    def on_enter(self) -> None:
        raise NotImplementedError("TODO: subscribe to inference_service.result_ready")

    def on_leave(self) -> None:
        raise NotImplementedError("TODO: unsubscribe from inference_service.result_ready")

    def refresh(self) -> None:
        raise NotImplementedError("TODO: refresh displayed counts/overlay")
