"""Video display widget: renders a frame + overlay (bbox, track ID, zone/line,
velocity). Shared by live_page.py and calibration_page.py. Uses QGraphicsView.
Updated only via Signal (frame/result) — never calls camera/model code directly.

TODO: implement QGraphicsView-based rendering + overlay drawing.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import QGraphicsView


class VideoView(QGraphicsView):
    def set_frame(self, frame: np.ndarray) -> None:
        raise NotImplementedError("TODO: render frame into the QGraphicsScene")

    def set_overlay_visible(self, visible: bool) -> None:
        raise NotImplementedError("TODO: toggle bbox/track/zone overlay drawing")
