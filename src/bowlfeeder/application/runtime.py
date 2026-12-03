"""Strict YAML configuration with domain-nested RunConfig; loaded explicitly."""

from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from typing import Literal

import yaml

from bowlfeeder.core.models import FrameGeometry, PixelFormat


class ConfigurationError(ValueError):
    """Actionable invalid configuration, including unknown/duplicate keys."""


class _UniqueLoader(yaml.SafeLoader):
    pass


def _mapping(loader: _UniqueLoader, node: yaml.MappingNode) -> dict:
    result: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ConfigurationError("YAML keys must be unique strings")
        result[key] = loader.construct_object(value_node)
    return result


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


@dataclass(frozen=True, slots=True)
class SyntheticSourceConfig:
    width: int
    height: int
    pixel_format: PixelFormat
    frames: int
    fps: float
    kind: Literal["synthetic"] = "synthetic"

    @property
    def geometry(self) -> FrameGeometry:
        return FrameGeometry(self.width, self.height, self.pixel_format)


@dataclass(frozen=True, slots=True)
class VideoSourceConfig:
    path: str
    max_frames: int = 0
    fallback_fps: float = 30.0
    kind: Literal["video"] = "video"


@dataclass(frozen=True, slots=True)
class MindVisionSourceConfig:
    sdk_path: str
    dll_dir: str | None = None
    camera_index: int = 0
    timeout_ms: int = 1000
    exposure_us: float | None = None
    max_frames: int = 0
    kind: Literal["mindvision"] = "mindvision"


SourceConfig = SyntheticSourceConfig | VideoSourceConfig | MindVisionSourceConfig


@dataclass(frozen=True, slots=True)
class RoiConfig:
    x_min: int
    y_min: int
    x_max: int
    y_max: int

    def __post_init__(self) -> None:
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            raise ConfigurationError("vision.roi requires x_min < x_max and y_min < y_max")

    @property
    def width(self) -> int:
        return self.x_max - self.x_min

    @property
    def height(self) -> int:
        return self.y_max - self.y_min


@dataclass(frozen=True, slots=True)
class DetectorConfig:
    model_path: str
    conf_threshold: float = 0.25
    iou_threshold: float = 0.45
    kind: str = "yolo"


@dataclass(frozen=True, slots=True)
class TrackerConfig:
    iou_threshold: float = 0.2
    max_missed_frames: int = 5


@dataclass(frozen=True, slots=True)
class VisionConfig:
    roi: RoiConfig | None = None
    detector: DetectorConfig | None = None
    tracker: TrackerConfig = field(default_factory=TrackerConfig)


@dataclass(frozen=True, slots=True)
class PassageConfig:
    axis: str
    position: float
    direction: str = "forward"


@dataclass(frozen=True, slots=True)
class TrapConfig:
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    direction: str = "forward"
    timeout_frames: int = 5

    def __post_init__(self) -> None:
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            raise ConfigurationError("sensing.trap requires x_min < x_max and y_min < y_max")


@dataclass(frozen=True, slots=True)
class SensingConfig:
    passage: PassageConfig | None = None
    trap: TrapConfig | None = None


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    max_consecutive_timeouts: int = 3


@dataclass(frozen=True, slots=True)
class LoggingSettings:
    level: str = "INFO"


@dataclass(frozen=True, slots=True)
class RunConfig:
    source: SourceConfig
    vision: VisionConfig = field(default_factory=VisionConfig)
    sensing: SensingConfig = field(default_factory=SensingConfig)
    runtime: RuntimeSettings = field(default_factory=RuntimeSettings)
    logging: LoggingSettings = field(default_factory=LoggingSettings)

    def __post_init__(self) -> None:
        _validate_analysis_bounds(self.vision.roi, self.sensing)


def _validate_analysis_bounds(roi: RoiConfig | None, sensing: SensingConfig) -> None:
    """Ensure sensing geometry fits within the post-ROI analysis frame when ROI is explicit."""
    if roi is None:
        return
    if sensing.trap is not None:
        if sensing.trap.x_max > roi.width or sensing.trap.y_max > roi.height:
            raise ConfigurationError(
                "sensing.trap coordinates must fit within the post-ROI analysis frame"
            )
    if sensing.passage is not None:
        limit = roi.width if sensing.passage.axis == "x" else roi.height
        if sensing.passage.position > limit:
            raise ConfigurationError(
                "sensing.passage.position must fit within the post-ROI analysis frame"
            )


def _keys(value: object, expected: set[str], name: str) -> dict:
    if not isinstance(value, dict) or set(value) != expected:
        raise ConfigurationError(
            f"{name} requires exactly these keys: {', '.join(sorted(expected))}"
        )
    return value


def _nonempty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{name} must be a nonempty string")
    return value


def _integer(value: object, name: str, maximum: int, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigurationError(f"{name} must be an integer from {minimum} to {maximum}")
    return value


def _float_range(
    value: object, name: str, minimum: float, maximum: float, *, exclusive_min: bool = False
) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ConfigurationError(f"{name} must be finite")
    num = float(value)
    valid_min = num > minimum if exclusive_min else num >= minimum
    if not valid_min or num > maximum:
        raise ConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return num


def _parse_synthetic_source(src: dict) -> SyntheticSourceConfig:
    _keys(src, {"kind", "width", "height", "pixel_format", "frames", "fps"}, "source")
    try:
        pixel_format = PixelFormat(src["pixel_format"])
    except (ValueError, TypeError) as exc:
        raise ConfigurationError("source.pixel_format must be bgr8 or mono8") from exc
    return SyntheticSourceConfig(
        width=_integer(src["width"], "source.width", 4096),
        height=_integer(src["height"], "source.height", 4096),
        pixel_format=pixel_format,
        frames=_integer(src["frames"], "source.frames", 100000),
        fps=_float_range(src["fps"], "source.fps", 0.0, 10000.0, exclusive_min=True),
    )


def _parse_video_source(src: dict) -> VideoSourceConfig:
    _keys(src, {"kind", "path", "max_frames", "fallback_fps"}, "source")
    return VideoSourceConfig(
        path=_nonempty_str(src["path"], "source.path"),
        max_frames=_integer(src["max_frames"], "source.max_frames", 1000000, minimum=0),
        fallback_fps=_float_range(
            src["fallback_fps"], "source.fallback_fps", 0.0, 10000.0, exclusive_min=True
        ),
    )


def _parse_mindvision_source(src: dict) -> MindVisionSourceConfig:
    allowed = {
        "kind",
        "sdk_path",
        "dll_dir",
        "camera_index",
        "timeout_ms",
        "exposure_us",
        "max_frames",
    }
    required = {"kind", "sdk_path"}
    if not required.issubset(src) or not set(src).issubset(allowed):
        raise ConfigurationError("source (mindvision) has missing or unknown keys")
    dll_dir = None
    if src.get("dll_dir") is not None:
        dll_dir = _nonempty_str(src["dll_dir"], "source.dll_dir")
    exposure = None
    if src.get("exposure_us") is not None:
        exposure = _float_range(
            src["exposure_us"], "source.exposure_us", 0.0, 1e7, exclusive_min=True
        )
    return MindVisionSourceConfig(
        sdk_path=_nonempty_str(src["sdk_path"], "source.sdk_path"),
        dll_dir=dll_dir,
        camera_index=_integer(src.get("camera_index", 0), "source.camera_index", 64, minimum=0),
        timeout_ms=_integer(src.get("timeout_ms", 1000), "source.timeout_ms", 60000, minimum=1),
        exposure_us=exposure,
        max_frames=_integer(src.get("max_frames", 0), "source.max_frames", 1000000, minimum=0),
    )


def _parse_runtime_and_logging(data: dict) -> tuple[RuntimeSettings, LoggingSettings]:
    runtime = _keys(data["runtime"], {"max_consecutive_timeouts"}, "runtime")
    timeouts = _integer(
        runtime["max_consecutive_timeouts"], "runtime.max_consecutive_timeouts", 1000
    )
    logging_cfg = _keys(data["logging"], {"level"}, "logging")
    level = logging_cfg["level"]
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ConfigurationError("logging.level must be DEBUG, INFO, WARNING or ERROR")
    return RuntimeSettings(max_consecutive_timeouts=timeouts), LoggingSettings(level=level)


def _parse_vision(raw: object) -> VisionConfig:
    if raw is None:
        return VisionConfig()
    if not isinstance(raw, dict):
        raise ConfigurationError("vision must be a mapping")
    if not set(raw).issubset({"roi", "detector", "tracker"}):
        raise ConfigurationError("vision has unknown keys")
    roi = None
    if raw.get("roi") is not None:
        r = _keys(raw["roi"], {"x_min", "y_min", "x_max", "y_max"}, "vision.roi")
        roi = RoiConfig(
            _integer(r["x_min"], "roi.x_min", 4096, 0),
            _integer(r["y_min"], "roi.y_min", 4096, 0),
            _integer(r["x_max"], "roi.x_max", 4096, 1),
            _integer(r["y_max"], "roi.y_max", 4096, 1),
        )
    detector = None
    if raw.get("detector") is not None:
        detector_raw = dict(raw["detector"])
        kind = detector_raw.pop("kind", "yolo")
        if kind not in ("yolo", "template"):
            raise ConfigurationError("detector.kind must be yolo or template")
        d = _keys(
            detector_raw, {"model_path", "conf_threshold", "iou_threshold"}, "vision.detector"
        )
        detector = DetectorConfig(
            model_path=_nonempty_str(d["model_path"], "vision.detector.model_path"),
            conf_threshold=_float_range(d["conf_threshold"], "conf_threshold", 0.0, 1.0),
            iou_threshold=_float_range(d["iou_threshold"], "iou_threshold", 0.0, 1.0),
            kind=kind,
        )
    tracker = TrackerConfig()
    if raw.get("tracker") is not None:
        t = _keys(raw["tracker"], {"iou_threshold", "max_missed_frames"}, "vision.tracker")
        tracker = TrackerConfig(
            iou_threshold=_float_range(t["iou_threshold"], "tracker.iou_threshold", 0.0, 1.0),
            max_missed_frames=_integer(
                t["max_missed_frames"], "tracker.max_missed_frames", 1000, 0
            ),
        )
    return VisionConfig(roi=roi, detector=detector, tracker=tracker)


def _parse_sensing(raw: object) -> SensingConfig:
    if raw is None:
        return SensingConfig()
    if not isinstance(raw, dict):
        raise ConfigurationError("sensing must be a mapping")
    if not set(raw).issubset({"passage", "trap"}):
        raise ConfigurationError("sensing has unknown keys")
    passage = None
    if raw.get("passage") is not None:
        p = _keys(raw["passage"], {"axis", "position", "direction"}, "sensing.passage")
        if p["axis"] not in ("x", "y") or p["direction"] not in ("forward", "backward"):
            raise ConfigurationError("sensing.passage axis/direction is invalid")
        passage = PassageConfig(
            axis=p["axis"],
            position=_float_range(p["position"], "sensing.passage.position", 0.0, 10000.0),
            direction=p["direction"],
        )
    trap = None
    if raw.get("trap") is not None:
        tr = _keys(
            raw["trap"],
            {"x_min", "y_min", "x_max", "y_max", "direction", "timeout_frames"},
            "sensing.trap",
        )
        if tr["direction"] not in ("forward", "backward"):
            raise ConfigurationError("sensing.trap.direction must be forward or backward")
        trap = TrapConfig(
            x_min=_float_range(tr["x_min"], "trap.x_min", 0.0, 10000.0),
            y_min=_float_range(tr["y_min"], "trap.y_min", 0.0, 10000.0),
            x_max=_float_range(tr["x_max"], "trap.x_max", 0.0, 10000.0),
            y_max=_float_range(tr["y_max"], "trap.y_max", 0.0, 10000.0),
            direction=tr["direction"],
            timeout_frames=_integer(tr["timeout_frames"], "trap.timeout_frames", 1000, 1),
        )
    return SensingConfig(passage=passage, trap=trap)


def load_config(path: Path) -> RunConfig:
    try:
        return load_config_text(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigurationError(f"Cannot load YAML configuration: {exc}") from exc


def parse_config_document(text: str):
    """Strict safe YAML/JSON document parsing, also used for development data."""
    try:
        return yaml.load(text, Loader=_UniqueLoader)
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigurationError(f"Cannot load YAML configuration: {exc}") from exc


def load_config_text(text: str) -> RunConfig:
    data = parse_config_document(text)
    if not isinstance(data, dict) or "schema_version" not in data:
        raise ConfigurationError("config requires schema_version")
    schema_version = data["schema_version"]
    if type(schema_version) is not int or schema_version not in (1, 2):
        raise ConfigurationError("schema_version must be 1 or 2")

    if schema_version == 1:
        root = _keys(data, {"schema_version", "source", "runtime", "logging"}, "config")
        src = root["source"]
        if not isinstance(src, dict) or src.get("kind") != "synthetic":
            raise ConfigurationError("Phase 1 supports only source.kind: synthetic")
        runtime, logging_cfg = _parse_runtime_and_logging(root)
        return RunConfig(source=_parse_synthetic_source(src), runtime=runtime, logging=logging_cfg)

    allowed_root = {"schema_version", "source", "runtime", "logging", "vision", "sensing"}
    if not {"schema_version", "source", "runtime", "logging"}.issubset(data) or not set(
        data
    ).issubset(allowed_root):
        raise ConfigurationError("schema_version 2 has missing or unknown top-level sections")

    src = data["source"]
    if not isinstance(src, dict):
        raise ConfigurationError("source must be a mapping")
    kind = src.get("kind")
    if kind == "synthetic":
        source_cfg: SourceConfig = _parse_synthetic_source(src)
    elif kind == "video":
        source_cfg = _parse_video_source(src)
    elif kind == "mindvision":
        source_cfg = _parse_mindvision_source(src)
    else:
        raise ConfigurationError("source.kind must be 'synthetic', 'video' or 'mindvision'")

    runtime, logging_cfg = _parse_runtime_and_logging(data)
    return RunConfig(
        source=source_cfg,
        vision=_parse_vision(data.get("vision")),
        sensing=_parse_sensing(data.get("sensing")),
        runtime=runtime,
        logging=logging_cfg,
    )
