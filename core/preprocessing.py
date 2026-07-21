"""Frame -> model-ready tensor.

Letterbox/resize to `model.imgsz`, normalize, and (optionally) crop to the
configured ROI before/after letterboxing. The exact letterbox formula (pad
offsets and scale factor) must be recorded here so postfilter.py can decode
detection boxes back to original-frame coordinates correctly.

TODO: decide and document letterbox padding convention (e.g. centered vs
top-left) before implementing postfilter.py's box decoding.
"""
from __future__ import annotations

import numpy as np


def letterbox_resize(
    frame: np.ndarray, target_size: int
) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize+pad frame to a target_size x target_size square.

    Returns (resized_frame, scale, (pad_x, pad_y)) so callers can map model
    output coordinates back to the original frame.
    """
    raise NotImplementedError("TODO: implement letterbox resize")


def normalize(frame: np.ndarray) -> np.ndarray:
    """Scale pixel values to the range expected by the YOLO model (typically 0..1)."""
    raise NotImplementedError("TODO: implement normalization")


def crop_to_roi(
    frame: np.ndarray, roi: tuple[float, float, float, float]
) -> np.ndarray:
    """Crop frame to a normalized 0..1 ROI (x_min, x_max, y_min, y_max)."""
    raise NotImplementedError("TODO: implement ROI crop")
