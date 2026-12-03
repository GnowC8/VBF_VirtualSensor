"""User-seeded appearance baseline; no neural training or semantic trap inference."""

import cv2
import numpy as np

from bowlfeeder.core.models import BoundingBox, Detection, Detections, PixelFormat


class TemplateDetector:
    def __init__(self, model_path, *, conf_threshold=0.7, iou_threshold=0.3):
        self.template = cv2.imread(str(model_path), cv2.IMREAD_GRAYSCALE)
        if self.template is None or self.template.std() < 2:
            raise ValueError("Select a textured part exemplar, not a uniform background")
        self.threshold = conf_threshold
        self.iou = iou_threshold

    def detect(self, frame):
        g = frame.geometry
        channels = 3 if g.pixel_format is PixelFormat.BGR8 else 1
        image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, channels)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if channels == 3 else image[:, :, 0]
        # Reduced search resolution keeps this baseline usable on CPU.
        scale = min(1.0, 800 / g.width)
        gray = cv2.resize(gray, None, fx=scale, fy=scale)
        candidates = []
        for factor in (0.85, 1.0, 1.15):
            t = cv2.resize(self.template, None, fx=scale * factor, fy=scale * factor)
            h, w = t.shape
            if min(h, w) < 4 or h > gray.shape[0] or w > gray.shape[1]:
                continue
            scores = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
            for _ in range(24):
                _, score, _, (x, y) = cv2.minMaxLoc(scores)
                if not np.isfinite(score) or score < self.threshold:
                    break
                candidates.append((score, (x / scale, y / scale, (x + w) / scale, (y + h) / scale)))
                scores[
                    max(0, y - h // 2) : y + h // 2 + 1, max(0, x - w // 2) : x + w // 2 + 1
                ] = -1
        accepted = []
        for score, b in sorted(candidates, reverse=True):
            if any(self._overlap(b, old.box) > self.iou for old in accepted):
                continue
            accepted.append(Detection(BoundingBox(*b), min(1.0, score), "phoi"))
        return Detections(frame.stamp, g, tuple(accepted))

    @staticmethod
    def _overlap(a, b):
        overlap = max(0, min(a[2], b.x_max) - max(a[0], b.x_min)) * max(
            0, min(a[3], b.y_max) - max(a[1], b.y_min)
        )
        area = (a[2] - a[0]) * (a[3] - a[1]) + (b.x_max - b.x_min) * (b.y_max - b.y_min)
        return overlap / max(1, area - overlap)
