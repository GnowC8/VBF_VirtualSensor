"""Ultralytics YOLO detector adapter adhering to the core Detector protocol."""

from pathlib import Path

from bowlfeeder.core.models import (
    BoundingBox,
    Detection,
    Detections,
    FramePacket,
    PixelFormat,
    nonnegative,
)


class YoloDetector:
    """Runs YOLO object detection on FramePacket and clamps boxes to frame geometry."""

    def __init__(
        self,
        model_path: Path | str,
        *,
        conf_threshold: float = 0.25,
        iou_threshold: float = 0.45,
        device: str | None = None,
        model=None,
    ) -> None:
        nonnegative(conf_threshold, "conf_threshold")
        nonnegative(iou_threshold, "iou_threshold")
        if conf_threshold > 1.0 or iou_threshold > 1.0:
            raise ValueError("thresholds must be between 0 and 1")
        self._model_path = Path(model_path)
        self._conf = float(conf_threshold)
        self._iou = float(iou_threshold)
        self._device = device
        self._model = model

    def _ensure_model(self):
        if self._model is None:
            if not self._model_path.is_file():
                raise OSError(f"YOLO model weight file not found: {self._model_path}")
            from ultralytics import YOLO

            self._model = YOLO(str(self._model_path))
        return self._model

    def detect(self, frame: FramePacket) -> Detections:
        import numpy as np

        geom = frame.geometry
        if geom.pixel_format is PixelFormat.BGR8:
            image = np.frombuffer(frame.pixels, dtype=np.uint8).reshape(
                (geom.height, geom.width, 3)
            )
        else:
            mono = np.frombuffer(frame.pixels, dtype=np.uint8).reshape((geom.height, geom.width))
            image = np.stack((mono, mono, mono), axis=-1)

        model = self._ensure_model()
        kwargs = {
            "conf": self._conf,
            "iou": self._iou,
            "verbose": False,
            "save": False,
            "save_txt": False,
            "save_crop": False,
            "show": False,
        }
        if self._device is not None:
            kwargs["device"] = self._device
        results = model.predict(image, **kwargs)
        items: list[Detection] = []
        if results:
            result = results[0]
            names = getattr(result, "names", None) or getattr(model, "names", {})
            boxes = getattr(result, "boxes", None)
            if boxes is not None and len(boxes) > 0:
                xyxy_list = boxes.xyxy.tolist()
                conf_list = boxes.conf.tolist()
                cls_list = boxes.cls.tolist()
                for (x1, y1, x2, y2), score, cls_idx in zip(xyxy_list, conf_list, cls_list):
                    clamped_x1 = max(0.0, min(float(x1), float(geom.width)))
                    clamped_y1 = max(0.0, min(float(y1), float(geom.height)))
                    clamped_x2 = max(0.0, min(float(x2), float(geom.width)))
                    clamped_y2 = max(0.0, min(float(y2), float(geom.height)))
                    if clamped_x1 >= clamped_x2 or clamped_y1 >= clamped_y2:
                        continue
                    clamped_score = max(0.0, min(float(score), 1.0))
                    label_key = int(cls_idx)
                    label = (
                        str(names.get(label_key, label_key))
                        if isinstance(names, dict)
                        else str(names[label_key])
                    )
                    items.append(
                        Detection(
                            BoundingBox(clamped_x1, clamped_y1, clamped_x2, clamped_y2),
                            clamped_score,
                            label,
                        )
                    )
        return Detections(frame.stamp, geom, tuple(items))
