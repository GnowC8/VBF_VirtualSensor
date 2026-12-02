"""Camera preview running through the single application Pipeline."""

import logging

from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.core.models import (
    CountSnapshot,
    Detections,
    FramePacket,
    PixelFormat,
    TrackingStep,
)


class _IdentityPreprocessor:
    def process(self, frame: FramePacket) -> FramePacket:
        return frame


class _EmptyDetector:
    def detect(self, frame: FramePacket) -> Detections:
        return Detections(frame.stamp, frame.geometry, ())


class _EmptyTracker:
    def update(self, detections: Detections) -> TrackingStep:
        return TrackingStep(detections.stamp, detections.geometry, ())


class _DisabledObserver:
    def observe(self, step: TrackingStep) -> tuple:
        return ()


class _DisabledCorrelator:
    def correlate(self, events: tuple) -> tuple:
        return ()


class _NoOpSensor:
    def __init__(self, run_id: str) -> None:
        self._run_id = run_id

    def accept(self, events: tuple) -> tuple:
        return ()

    def snapshot(self) -> CountSnapshot:
        return CountSnapshot(run_id=self._run_id, ok=0, ng=0, unknown=0)


class _NoOpSink:
    def write(self, events: tuple, correlations: tuple) -> None:
        pass


class _PreviewObserver:
    """StepObserver + RunControl for bounded-frame OpenCV camera preview."""

    def __init__(self, *, frames: int, cv2_mod, np_mod, title: str, logger: logging.Logger):
        self._frames = frames
        self._cv2 = cv2_mod
        self._np = np_mod
        self._title = title
        self._logger = logger
        self.count = 0
        self.last_geometry = None
        self._stop = False

    def should_stop(self) -> bool:
        return self._stop or (self._frames > 0 and self.count >= self._frames)

    def wait_if_paused(self) -> None:
        pass

    def on_step(self, frame, detections, step, events, correlations, counts) -> None:
        self.count += 1
        self.last_geometry = frame.geometry
        self._logger.info(
            "camera_frame_received",
            extra={
                "fields": {
                    "frames": self.count,
                    "sequence": frame.stamp.sequence,
                    "width": frame.geometry.width,
                    "height": frame.geometry.height,
                    "pixel_format": frame.geometry.pixel_format,
                }
            },
        )
        if self._cv2 is not None:
            shape = (frame.geometry.height, frame.geometry.width)
            if frame.geometry.pixel_format is PixelFormat.BGR8:
                shape += (3,)
            image = self._np.frombuffer(frame.pixels, dtype=self._np.uint8).reshape(shape)
            self._cv2.imshow(self._title, image)
            if self._cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                self._stop = True
            elif self._cv2.getWindowProperty(self._title, self._cv2.WND_PROP_VISIBLE) < 1:
                self._stop = True


def preview(source, *, frames=0, headless=False, max_timeouts=5, logger=None):
    if frames < 0 or max_timeouts <= 0:
        raise ValueError("frames must be nonnegative and max_timeouts positive")
    logger = logger if logger is not None else logging.getLogger(__name__)
    cv2 = np = None
    if not headless:
        import cv2
        import numpy as np

    title = "MindVision camera - Q / Esc to close"
    observer = _PreviewObserver(frames=frames, cv2_mod=cv2, np_mod=np, title=title, logger=logger)
    run_id = getattr(source, "_run_id", "camera-preview")
    pipeline = Pipeline(
        run_id=run_id,
        source=source,
        preprocessor=_IdentityPreprocessor(),
        detector=_EmptyDetector(),
        tracker=_EmptyTracker(),
        trap_observer=_DisabledObserver(),
        passage_observer=_DisabledObserver(),
        correlator=_DisabledCorrelator(),
        sensor=_NoOpSensor(run_id),
        sink=_NoOpSink(),
        max_consecutive_timeouts=max_timeouts,
        step_observer=observer,
        run_control=observer,
    )
    try:
        if cv2 is not None:
            cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        summary = pipeline.run()
    finally:
        if cv2 is not None:
            cv2.destroyAllWindows()
    last = observer.last_geometry
    return {
        "mode": "mindvision_camera",
        "frames": summary.frames,
        "timeouts": summary.timeouts,
        "width": last.width if last else None,
        "height": last.height if last else None,
        "pixel_format": last.pixel_format if last else None,
        "timestamp_basis": "host_monotonic",
    }
