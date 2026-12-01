"""Strict YAML configuration; loaded explicitly, never at import time."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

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
class RunConfig:
    width: int
    height: int
    pixel_format: PixelFormat
    frames: int
    fps: float
    max_consecutive_timeouts: int
    log_level: str
    source_kind: str = "synthetic"
    video_path: str | None = None
    roi: tuple[int, int, int, int] | None = None
    model_path: str | None = None
    conf_threshold: float = 0.25
    iou_threshold: float = 0.45
    tracker_iou_threshold: float = 0.2
    tracker_max_missed: int = 5
    passage_axis: str | None = None
    passage_position: float | None = None
    passage_direction: str = "forward"
    trap_zone: tuple[float, float, float, float] | None = None
    trap_direction: str = "forward"
    trap_timeout_frames: int = 5

    @property
    def geometry(self) -> FrameGeometry:
        return FrameGeometry(self.width, self.height, self.pixel_format)


def _keys(value: object, expected: set[str], name: str) -> dict:
    if not isinstance(value, dict) or set(value) != expected:
        raise ConfigurationError(
            f"{name} requires exactly these keys: {', '.join(sorted(expected))}"
        )
    return value


def _integer(value: object, name: str, maximum: int, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigurationError(f"{name} must be an integer from {minimum} to {maximum}")
    return value


def _float_range(value: object, name: str, minimum: float, maximum: float) -> float:
    if (
        type(value) not in (int, float)
        or not isfinite(value)
        or not minimum <= float(value) <= maximum
    ):
        raise ConfigurationError(f"{name} must be finite and between {minimum} and {maximum}")
    return float(value)


def load_config(path: Path) -> RunConfig:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueLoader)
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigurationError(f"Cannot load YAML configuration: {exc}") from exc
    if not isinstance(data, dict) or "schema_version" not in data:
        raise ConfigurationError("config requires schema_version")
    schema_version = data["schema_version"]
    if type(schema_version) is not int or schema_version not in (1, 2):
        raise ConfigurationError("schema_version must be 1 or 2")

    if schema_version == 1:
        root = _keys(data, {"schema_version", "source", "runtime", "logging"}, "config")
        source = _keys(
            root["source"], {"kind", "width", "height", "pixel_format", "frames", "fps"}, "source"
        )
        if source["kind"] != "synthetic":
            raise ConfigurationError("Phase 1 supports only source.kind: synthetic")
        width = _integer(source["width"], "source.width", 4096)
        height = _integer(source["height"], "source.height", 4096)
        frames = _integer(source["frames"], "source.frames", 100000)
        try:
            pixel_format = PixelFormat(source["pixel_format"])
        except (ValueError, TypeError) as exc:
            raise ConfigurationError("source.pixel_format must be bgr8 or mono8") from exc
        fps = source["fps"]
        if type(fps) not in (int, float) or not isfinite(fps) or not 0 < fps <= 10000:
            raise ConfigurationError("source.fps must be finite and between 0 and 10000")
        runtime = _keys(root["runtime"], {"max_consecutive_timeouts"}, "runtime")
        timeouts = _integer(
            runtime["max_consecutive_timeouts"], "runtime.max_consecutive_timeouts", 1000
        )
        logging_cfg = _keys(root["logging"], {"level"}, "logging")
        if logging_cfg["level"] not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise ConfigurationError("logging.level must be DEBUG, INFO, WARNING or ERROR")
        return RunConfig(
            width, height, pixel_format, frames, float(fps), timeouts, logging_cfg["level"]
        )

    # schema_version == 2: supports synthetic or video source plus optional vision/sensing blocks.
    allowed_root = {"schema_version", "source", "runtime", "logging", "vision", "sensing"}
    if not {"schema_version", "source", "runtime", "logging"}.issubset(data) or not set(
        data
    ).issubset(allowed_root):
        raise ConfigurationError("schema_version 2 has missing or unknown top-level sections")

    src = data["source"]
    if not isinstance(src, dict) or src.get("kind") not in ("synthetic", "video"):
        raise ConfigurationError("source.kind must be 'synthetic' or 'video'")
    kind = src["kind"]
    if kind == "synthetic":
        _keys(src, {"kind", "width", "height", "pixel_format", "frames", "fps"}, "source")
        width = _integer(src["width"], "source.width", 4096)
        height = _integer(src["height"], "source.height", 4096)
        frames = _integer(src["frames"], "source.frames", 100000)
        pixel_format = PixelFormat(src["pixel_format"])
        fps = _float_range(src["fps"], "source.fps", 0.001, 10000.0)
        video_path = None
    else:
        _keys(src, {"kind", "path", "max_frames", "fallback_fps"}, "source")
        if not isinstance(src["path"], str) or not src["path"].strip():
            raise ConfigurationError("source.path must be a nonempty string")
        video_path = src["path"]
        frames = _integer(src["max_frames"], "source.max_frames", 1000000, minimum=0)
        fps = _float_range(src["fallback_fps"], "source.fallback_fps", 0.001, 10000.0)
        width, height, pixel_format = 1, 1, PixelFormat.BGR8

    runtime = _keys(data["runtime"], {"max_consecutive_timeouts"}, "runtime")
    timeouts = _integer(
        runtime["max_consecutive_timeouts"], "runtime.max_consecutive_timeouts", 1000
    )
    logging_cfg = _keys(data["logging"], {"level"}, "logging")
    if logging_cfg["level"] not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ConfigurationError("logging.level must be DEBUG, INFO, WARNING or ERROR")

    roi = None
    model_path = None
    conf_th = 0.25
    iou_th = 0.45
    trk_iou = 0.2
    trk_missed = 5
    if "vision" in data and data["vision"] is not None:
        v = data["vision"]
        if not isinstance(v, dict):
            raise ConfigurationError("vision must be a mapping")
        if "roi" in v and v["roi"] is not None:
            r = _keys(v["roi"], {"x_min", "y_min", "x_max", "y_max"}, "vision.roi")
            roi = (
                _integer(r["x_min"], "roi.x_min", 4096, 0),
                _integer(r["y_min"], "roi.y_min", 4096, 0),
                _integer(r["x_max"], "roi.x_max", 4096, 1),
                _integer(r["y_max"], "roi.y_max", 4096, 1),
            )
        if "detector" in v and v["detector"] is not None:
            d = _keys(
                v["detector"],
                {"model_path", "conf_threshold", "iou_threshold"},
                "vision.detector",
            )
            if not isinstance(d["model_path"], str) or not d["model_path"].strip():
                raise ConfigurationError("vision.detector.model_path must be a nonempty string")
            model_path = d["model_path"]
            conf_th = _float_range(d["conf_threshold"], "conf_threshold", 0.0, 1.0)
            iou_th = _float_range(d["iou_threshold"], "iou_threshold", 0.0, 1.0)
        if "tracker" in v and v["tracker"] is not None:
            t = _keys(v["tracker"], {"iou_threshold", "max_missed_frames"}, "vision.tracker")
            trk_iou = _float_range(t["iou_threshold"], "tracker.iou_threshold", 0.0, 1.0)
            trk_missed = _integer(t["max_missed_frames"], "tracker.max_missed_frames", 1000, 0)

    p_axis = None
    p_pos = None
    p_dir = "forward"
    trap_z = None
    trap_dir = "forward"
    trap_to = 5
    if "sensing" in data and data["sensing"] is not None:
        s = data["sensing"]
        if not isinstance(s, dict):
            raise ConfigurationError("sensing must be a mapping")
        if "passage" in s and s["passage"] is not None:
            p = _keys(s["passage"], {"axis", "position", "direction"}, "sensing.passage")
            if p["axis"] not in ("x", "y") or p["direction"] not in ("forward", "backward"):
                raise ConfigurationError("sensing.passage axis/direction is invalid")
            p_axis = p["axis"]
            p_pos = _float_range(p["position"], "sensing.passage.position", 0.0, 10000.0)
            p_dir = p["direction"]
        if "trap" in s and s["trap"] is not None:
            tr = _keys(
                s["trap"],
                {"x_min", "y_min", "x_max", "y_max", "direction", "timeout_frames"},
                "sensing.trap",
            )
            if tr["direction"] not in ("forward", "backward"):
                raise ConfigurationError("sensing.trap.direction must be forward or backward")
            trap_z = (
                _float_range(tr["x_min"], "trap.x_min", 0.0, 10000.0),
                _float_range(tr["y_min"], "trap.y_min", 0.0, 10000.0),
                _float_range(tr["x_max"], "trap.x_max", 0.0, 10000.0),
                _float_range(tr["y_max"], "trap.y_max", 0.0, 10000.0),
            )
            trap_dir = tr["direction"]
            trap_to = _integer(tr["timeout_frames"], "trap.timeout_frames", 1000, 1)

    return RunConfig(
        width=width,
        height=height,
        pixel_format=pixel_format,
        frames=frames,
        fps=fps,
        max_consecutive_timeouts=timeouts,
        log_level=logging_cfg["level"],
        source_kind=kind,
        video_path=video_path,
        roi=roi,
        model_path=model_path,
        conf_threshold=conf_th,
        iou_threshold=iou_th,
        tracker_iou_threshold=trk_iou,
        tracker_max_missed=trk_missed,
        passage_axis=p_axis,
        passage_position=p_pos,
        passage_direction=p_dir,
        trap_zone=trap_z,
        trap_direction=trap_dir,
        trap_timeout_frames=trap_to,
    )
