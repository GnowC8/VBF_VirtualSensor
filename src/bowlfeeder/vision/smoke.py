"""Non-scientific components: no detection or tracking is attempted."""

from bowlfeeder.core.models import Detections, FramePacket, TrackingStep


class IdentityPreprocessor:
    def process(self, frame: FramePacket) -> FramePacket:
        return frame


class EmptyDetector:
    def detect(self, frame: FramePacket) -> Detections:
        return Detections(frame.stamp, frame.geometry, ())


class EmptyTracker:
    def update(self, detections: Detections) -> TrackingStep:
        if detections.items:
            raise ValueError("smoke tracker accepts empty detections only")
        return TrackingStep(detections.stamp, detections.geometry, ())
