"""Zone/line geometry from normalized 0..1 config coordinates.

Pure logic, no I/O, no Qt — must stay importable and testable standalone (see
PROJECT_SPEC.md section 1, rule 1). Callers in `application/` construct
`ZoneGeometry` from `ConfigService.settings.geometry`; callers in
`tools/run_pipeline_offline.py` construct it from a plain dict loaded via
`utils/config_loader.load_yaml`. Either way, `ZoneManager` itself never reads
config directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ZoneGeometry:
    motion_axis: Literal["x", "y"]
    motion_direction: Literal["positive", "negative"]
    line_1: float
    line_2: float
    zone_bounds: dict[str, tuple[float, float]]

    @classmethod
    def from_config(cls, geometry_cfg: dict) -> "ZoneGeometry":
        zones = geometry_cfg["zones"]
        return cls(
            motion_axis=geometry_cfg["motion_axis"],
            motion_direction=geometry_cfg["motion_direction"],
            line_1=geometry_cfg["line_1"],
            line_2=geometry_cfg["line_2"],
            zone_bounds={name: tuple(bounds) for name, bounds in zones.items()},
        )


class ZoneManager:
    """Zone membership and line-crossing checks along the configured motion axis."""

    def __init__(self, geometry: ZoneGeometry) -> None:
        self._geometry = geometry

    def position_along_axis(self, point_xy: tuple[float, float]) -> float:
        """Normalized 0..1 position along the motion axis, oriented so it
        increases in the direction of travel regardless of raw axis sign.
        """
        x, y = point_xy
        raw = x if self._geometry.motion_axis == "x" else y
        return raw if self._geometry.motion_direction == "positive" else 1.0 - raw

    def zone_of(self, point_xy: tuple[float, float]) -> str | None:
        """Return the zone name containing point_xy, or None if outside all zones."""
        pos = self.position_along_axis(point_xy)
        for name, (lo, hi) in self._geometry.zone_bounds.items():
            if lo <= pos < hi:
                return name
        return None

    def crossed_line_1(
        self, prev_xy: tuple[float, float], curr_xy: tuple[float, float]
    ) -> bool:
        return self._crossed(prev_xy, curr_xy, self._geometry.line_1)

    def crossed_line_2(
        self, prev_xy: tuple[float, float], curr_xy: tuple[float, float]
    ) -> bool:
        return self._crossed(prev_xy, curr_xy, self._geometry.line_2)

    def _crossed(
        self,
        prev_xy: tuple[float, float],
        curr_xy: tuple[float, float],
        line_pos: float,
    ) -> bool:
        prev_pos = self.position_along_axis(prev_xy)
        curr_pos = self.position_along_axis(curr_xy)
        return prev_pos < line_pos <= curr_pos
