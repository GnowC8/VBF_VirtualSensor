"""Single source of truth for app configuration: load, validate, get/update, notify.

[RT] fields apply immediately; [RS] fields require a pipeline restart to take
effect (see PROJECT_SPEC.md section 4). RESTART_REQUIRED_FIELDS below lists the
dotted-path [RS] fields from config/settings.yaml; anything not listed is [RT].
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from PySide6.QtCore import QObject, Signal
from pydantic import BaseModel

from utils.config_loader import load_yaml


class AppSettings(BaseModel):
    name: str
    version: str
    ui_language: str


class VideoFileSettings(BaseModel):
    path: Path
    loop: bool
    playback_fps: float | None = None


class SourceSettings(BaseModel):
    mode: Literal["camera", "video_file"]
    video_file: VideoFileSettings


class CameraSettings(BaseModel):
    serial: str
    resolution: tuple[int, int]
    pixel_format: str
    target_fps: int
    exposure_ms: float
    gain: float
    auto_exposure: bool
    trigger_mode: Literal["continuous", "hardware_trigger"]


class ModelSettings(BaseModel):
    weights_path: Path
    device: str
    imgsz: int
    conf_threshold: float
    iou_threshold: float
    half_precision: bool
    class_map: dict[int, str]


class RoiSettings(BaseModel):
    x_min: float
    x_max: float
    y_min: float
    y_max: float


class ZonesSettings(BaseModel):
    zone1: tuple[float, float]
    zone2: tuple[float, float]
    zone3: tuple[float, float]


class GeometrySettings(BaseModel):
    motion_axis: Literal["x", "y"]
    motion_direction: Literal["positive", "negative"]
    roi: RoiSettings
    line_1: float
    line_2: float
    zones: ZonesSettings


class KalmanSettings(BaseModel):
    model: str
    process_noise_q: float
    measurement_noise_r: float
    max_missed_frames: int


class AssociationSettings(BaseModel):
    max_match_distance_px: float


class VelocityEstimationSettings(BaseModel):
    smoothing_window: int


class TrackingSettings(BaseModel):
    method: str
    kalman: KalmanSettings
    association: AssociationSettings
    velocity_estimation: VelocityEstimationSettings


class CountingSettings(BaseModel):
    count_at: str
    latch_decision_once: bool


class OrientationSettings(BaseModel):
    decision_point: str
    majority_voting: bool
    min_votes: int


class SystemLatencySettings(BaseModel):
    t_camera_ms: float
    t_inference_ms: float
    t_pc_to_plc_ms: float
    t_plc_scan_ms: float
    t_valve_ms: float
    safety_margin_ms: float

    @property
    def t_total_ms(self) -> float:
        """Worst-case latency budget, computed in code — see docs/algorithm.md."""
        return (
            self.t_camera_ms
            + self.t_inference_ms
            + self.t_pc_to_plc_ms
            + self.t_plc_scan_ms
            + self.t_valve_ms
            + self.safety_margin_ms
        )


class PlcSettings(BaseModel):
    protocol: str
    ip: str
    port: int
    trigger_register: int


class ActuationSettings(BaseModel):
    enabled: bool
    fire_lead_bias_ms: float
    pulse_duration_ms: float
    plc: PlcSettings


class LoggingSettings(BaseModel):
    event_log_path: Path
    save_annotated_video: bool
    save_frames_on_ng: bool
    log_level: str


class PipelineSettings(BaseModel):
    frame_queue_size: int
    result_queue_size: int
    drop_frames_when_full: bool


class UiSettings(BaseModel):
    theme: str
    qss_path: Path
    video_view_fps: int
    default_page: str
    show_debug_overlay: bool


class Settings(BaseModel):
    app: AppSettings
    source: SourceSettings
    camera: CameraSettings
    model: ModelSettings
    geometry: GeometrySettings
    tracking: TrackingSettings
    counting: CountingSettings
    orientation: OrientationSettings
    system_latency: SystemLatencySettings
    actuation: ActuationSettings
    logging: LoggingSettings
    pipeline: PipelineSettings
    ui: UiSettings


RESTART_REQUIRED_FIELDS: frozenset[str] = frozenset(
    {
        "source.mode",
        "camera.serial",
        "camera.resolution",
        "camera.pixel_format",
        "camera.target_fps",
        "camera.trigger_mode",
        "model.weights_path",
        "model.device",
        "model.imgsz",
        "model.half_precision",
        "system_latency.t_camera_ms",
        "system_latency.t_inference_ms",
        "system_latency.t_pc_to_plc_ms",
        "system_latency.t_plc_scan_ms",
        "system_latency.t_valve_ms",
        "actuation.plc.protocol",
        "actuation.plc.ip",
        "actuation.plc.port",
        "actuation.plc.trigger_register",
    }
)


class ConfigService(QObject):
    """Owns the validated settings tree.

    Other layers must read config through get()/update() and subscribe to
    config_changed, rather than reading config/settings.yaml directly — this
    is the single owner of configuration state, mirroring the single-owner
    rule for camera_service/inference_service.
    """

    config_changed = Signal(str, object)  # (dotted_key, new_value)

    _instance: "ConfigService | None" = None

    def __init__(self, settings_path: Path) -> None:
        super().__init__()
        self._settings_path = settings_path
        self._raw: dict[str, Any] = load_yaml(settings_path)
        self._settings = Settings(**self._raw)

    @classmethod
    def instance(cls, settings_path: Path | None = None) -> "ConfigService":
        """Return the single ConfigService instance, creating it on first call."""
        if cls._instance is None:
            if settings_path is None:
                raise ValueError("settings_path is required on first instance() call")
            cls._instance = cls(settings_path)
        return cls._instance

    @property
    def settings(self) -> Settings:
        return self._settings

    def get(self, dotted_key: str) -> Any:
        """Look up a value by dotted path, e.g. get('camera.exposure_ms')."""
        node: Any = self._settings
        for part in dotted_key.split("."):
            node = getattr(node, part)
        return node

    def requires_restart(self, dotted_key: str) -> bool:
        return dotted_key in RESTART_REQUIRED_FIELDS

    def update(self, dotted_key: str, value: Any) -> None:
        """Set a value by dotted path, re-validate the whole tree, and notify
        subscribers via config_changed.

        Raises pydantic.ValidationError if the new value would make the
        config invalid — callers should catch this and reject the edit
        rather than leave the service in a partially-updated state.
        """
        parts = dotted_key.split(".")
        raw = self._raw
        for part in parts[:-1]:
            raw = raw[part]
        old_value = raw.get(parts[-1])
        raw[parts[-1]] = value
        try:
            self._settings = Settings(**self._raw)
        except Exception:
            raw[parts[-1]] = old_value
            raise
        self.config_changed.emit(dotted_key, value)
