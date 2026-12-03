"""Read-only presentation adapter: immutable core snapshots -> JSON + JPEG."""

from dataclasses import asdict
from time import monotonic_ns
from typing import Any

import cv2
import numpy as np

from bowlfeeder.application.runtime import RunConfig
from bowlfeeder.core.events import EventCorrelation, PassageEvent, SensorEvent, TrapEvent
from bowlfeeder.core.models import (
    CountSnapshot,
    Detections,
    FrameGeometry,
    FramePacket,
    FrameStamp,
    PixelFormat,
    TimestampBasis,
    TrackingStep,
)


def decode_still_image(path):
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ValueError("Cannot decode image")
    h, w = image.shape[:2]
    if w * h > 40_000_000:
        raise ValueError("Image exceeds 40 megapixels")
    return FramePacket(
        FrameStamp(
            "annotation", "still", path.name, 0, 0.0, TimestampBasis.STILL_IMAGE, monotonic_ns()
        ),
        FrameGeometry(w, h, PixelFormat.BGR8),
        image.tobytes(),
    )


def encode_frame_jpeg(frame: FramePacket, *, quality: int = 85) -> bytes:
    """Encode a FramePacket into JPEG bytes outside Pipeline timing."""
    geom = frame.geometry
    if geom.pixel_format is PixelFormat.BGR8:
        image = np.frombuffer(frame.pixels, dtype=np.uint8).reshape((geom.height, geom.width, 3))
    else:
        image = np.frombuffer(frame.pixels, dtype=np.uint8).reshape((geom.height, geom.width))
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise ValueError("Failed to encode frame as JPEG")
    return buf.tobytes()


def save_exemplar(frame, box, path):
    g = frame.geometry
    x1, y1, x2, y2 = box
    if not (0 <= x1 < x2 <= g.width and 0 <= y1 < y2 <= g.height):
        raise ValueError("Exemplar must fit the source frame")
    if x2 - x1 < 8 or y2 - y1 < 8:
        raise ValueError("Exemplar must be at least 8 x 8 pixels")
    image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, 3)
    if not cv2.imwrite(str(path), image[y1:y2, x1:x2]):
        raise OSError("Cannot write exemplar")


def serialize_event(event: SensorEvent) -> dict[str, Any]:
    base: dict[str, Any] = {
        "event_type": type(event).__name__,
        "run_id": event.key.run_id,
        "event_id": event.key.event_id,
        "sequence": event.stamp.sequence,
        "source_time_s": event.stamp.source_time_s,
        "track_id": event.track_id,
        "policy_version": event.policy_version,
    }
    if isinstance(event, PassageEvent):
        base.update(
            {
                "boundary_id": event.boundary_id,
                "direction": event.direction,
                "classification": str(event.classification),
            }
        )
    elif isinstance(event, TrapEvent):
        base.update(
            {
                "trap_id": event.trap_id,
                "outcome": str(event.outcome),
            }
        )
    return base


def serialize_correlation(link: EventCorrelation) -> dict[str, Any]:
    return {
        "run_id": link.passage.run_id,
        "passage_event_id": link.passage.event_id,
        "trap_event_id": link.trap.event_id,
        "policy_version": link.policy_version,
    }


def serialize_overlay_config(config: RunConfig) -> dict[str, Any]:
    """Return analysis-frame sensing geometry for UI canvas overlays."""
    roi = config.vision.roi
    trap = config.sensing.trap
    passage = config.sensing.passage
    return {
        "roi": asdict(roi) if roi is not None else None,
        "trap": asdict(trap) if trap is not None else None,
        "passage": asdict(passage) if passage is not None else None,
    }


def serialize_step_metadata(
    *,
    frame: FramePacket,
    detections: Detections,
    step: TrackingStep,
    events: tuple[SensorEvent, ...],
    correlations: tuple[EventCorrelation, ...],
    counts: CountSnapshot,
    config: RunConfig | None = None,
) -> dict[str, Any]:
    """Serialize one immutable pipeline step with explicit run_id/sequence alignment."""
    stamp = frame.stamp
    geom = frame.geometry
    payload: dict[str, Any] = {
        "run_id": stamp.run_id,
        "session_id": stamp.session_id,
        "source_id": stamp.source_id,
        "sequence": stamp.sequence,
        "source_time_s": stamp.source_time_s,
        "timestamp_basis": str(stamp.timestamp_basis),
        "geometry": {
            "width": geom.width,
            "height": geom.height,
            "pixel_format": str(geom.pixel_format),
            "transforms": list(geom.transforms),
        },
        "detections": [
            {
                "box": asdict(det.box),
                "score": det.score,
                "model_label": det.model_label,
            }
            for det in detections.items
        ],
        "tracks": [
            {
                "track_id": trk.track_id,
                "box": asdict(trk.box),
                "evidence": str(trk.evidence),
                "classification": str(trk.classification),
            }
            for trk in step.tracks
        ],
        "events": [serialize_event(ev) for ev in events],
        "correlations": [serialize_correlation(link) for link in correlations],
        "counts": {
            "ok": counts.ok,
            "ng": counts.ng,
            "unknown": counts.unknown,
            "total": counts.total,
        },
    }
    if config is not None:
        payload["overlay"] = serialize_overlay_config(config)
    return payload


def encode_frame_png(frame):
    g = frame.geometry
    image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
    ok, buffer = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("PNG encoding failed")
    return buffer.tobytes()
