"""Analysis-frame pixels, owned packed images and explicitly scoped time."""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite


def require_name(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")


def nonnegative(value: float, name: str) -> None:
    if not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")


class TimestampBasis(StrEnum):
    STILL_IMAGE = "still_image"
    SYNTHETIC = "synthetic"
    VIDEO_PTS = "video_pts"
    VIDEO_FPS_ESTIMATED = "video_fps_estimated"
    DEVICE = "device"
    HOST_MONOTONIC = "host_monotonic"


class PixelFormat(StrEnum):
    BGR8 = "bgr8"
    MONO8 = "mono8"


class Classification(StrEnum):
    OK = "ok"
    NG = "ng"
    UNKNOWN = "unknown"


class Evidence(StrEnum):
    OBSERVED = "observed"
    PREDICTED = "predicted"


@dataclass(frozen=True, slots=True)
class FrameStamp:
    run_id: str
    session_id: str
    source_id: str
    sequence: int
    source_time_s: float
    timestamp_basis: TimestampBasis
    acquired_monotonic_ns: int

    def __post_init__(self) -> None:
        for name in ("run_id", "session_id", "source_id"):
            require_name(getattr(self, name), name)
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("sequence must be a nonnegative integer")
        nonnegative(self.source_time_s, "source_time_s")
        if not isinstance(self.timestamp_basis, TimestampBasis):
            raise ValueError("timestamp_basis must be explicit")
        if type(self.acquired_monotonic_ns) is not int or self.acquired_monotonic_ns < 0:
            raise ValueError("acquired_monotonic_ns must be a nonnegative integer")


@dataclass(frozen=True, slots=True)
class FrameGeometry:
    width: int
    height: int
    pixel_format: PixelFormat
    # Ordered transformations from original source to analysis geometry.
    transforms: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if any(type(v) is not int or v <= 0 for v in (self.width, self.height)):
            raise ValueError("frame dimensions must be positive integers")
        if not isinstance(self.pixel_format, PixelFormat):
            raise ValueError("pixel_format must be explicit")
        if not isinstance(self.transforms, tuple):
            raise ValueError("transforms must be an immutable tuple")
        for transform in self.transforms:
            require_name(transform, "transform")

    @property
    def byte_count(self) -> int:
        return self.width * self.height * (3 if self.pixel_format is PixelFormat.BGR8 else 1)


@dataclass(frozen=True, slots=True)
class FramePacket:
    stamp: FrameStamp
    geometry: FrameGeometry
    # Immutable, owned, tightly packed rows, never an SDK pointer or mutable view.
    pixels: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.pixels, bytes) or len(self.pixels) != self.geometry.byte_count:
            raise ValueError("pixels must be owned packed bytes matching geometry")


class ReadStatus(StrEnum):
    FRAME = "frame"
    TIMEOUT = "timeout"
    END = "end"


@dataclass(frozen=True, slots=True)
class FrameRead:
    status: ReadStatus
    packet: FramePacket | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, ReadStatus):
            raise ValueError("invalid read status")
        if (self.status is ReadStatus.FRAME) != (self.packet is not None):
            raise ValueError("only FRAME reads must contain a packet")


@dataclass(frozen=True, slots=True)
class BoundingBox:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    def __post_init__(self) -> None:
        for value in (self.x_min, self.y_min, self.x_max, self.y_max):
            nonnegative(value, "box coordinate")
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            raise ValueError("bounding box must have positive area")

    def fits(self, geometry: FrameGeometry) -> bool:
        return self.x_max <= geometry.width and self.y_max <= geometry.height


@dataclass(frozen=True, slots=True)
class Detection:
    box: BoundingBox
    score: float
    model_label: str

    def __post_init__(self) -> None:
        nonnegative(self.score, "score")
        if self.score > 1:
            raise ValueError("score must not exceed one")
        require_name(self.model_label, "model_label")


@dataclass(frozen=True, slots=True)
class Detections:
    stamp: FrameStamp
    geometry: FrameGeometry
    items: tuple[Detection, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.items, tuple) or any(
            not d.box.fits(self.geometry) for d in self.items
        ):
            raise ValueError("detections must be immutable and fit the analysis frame")


@dataclass(frozen=True, slots=True)
class TrackObservation:
    track_id: str
    box: BoundingBox
    evidence: Evidence
    classification: Classification = Classification.UNKNOWN

    def __post_init__(self) -> None:
        require_name(self.track_id, "track_id")
        if not isinstance(self.evidence, Evidence):
            raise ValueError("track evidence must distinguish observed and predicted")
        if not isinstance(self.classification, Classification):
            raise ValueError("invalid classification")


@dataclass(frozen=True, slots=True)
class TrackingStep:
    stamp: FrameStamp
    geometry: FrameGeometry
    tracks: tuple[TrackObservation, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.tracks, tuple):
            raise ValueError("tracks must be immutable")
        if len({t.track_id for t in self.tracks}) != len(self.tracks):
            raise ValueError("duplicate track ID in one step")
        if any(not t.box.fits(self.geometry) for t in self.tracks):
            raise ValueError("tracks must fit the analysis frame")


@dataclass(frozen=True, slots=True)
class CountSnapshot:
    run_id: str
    ok: int
    ng: int
    unknown: int

    @property
    def total(self) -> int:
        return self.ok + self.ng + self.unknown
