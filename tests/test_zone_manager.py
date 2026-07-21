"""core/zone_manager.py is implemented (not stubbed), so it gets real tests."""
from __future__ import annotations

import pytest

from core.zone_manager import ZoneGeometry, ZoneManager

GEOMETRY_CFG = {
    "motion_axis": "x",
    "motion_direction": "positive",
    "line_1": 0.45,
    "line_2": 0.75,
    "zones": {
        "zone1": [0.05, 0.45],
        "zone2": [0.45, 0.75],
        "zone3": [0.75, 0.95],
    },
}


def make_manager() -> ZoneManager:
    return ZoneManager(ZoneGeometry.from_config(GEOMETRY_CFG))


def test_zone_of_returns_correct_zone():
    manager = make_manager()
    assert manager.zone_of((0.10, 0.5)) == "zone1"
    assert manager.zone_of((0.50, 0.5)) == "zone2"
    assert manager.zone_of((0.80, 0.5)) == "zone3"
    assert manager.zone_of((0.99, 0.5)) is None


def test_crossed_line_1_detects_forward_crossing():
    manager = make_manager()
    assert manager.crossed_line_1((0.40, 0.5), (0.50, 0.5)) is True
    assert manager.crossed_line_1((0.10, 0.5), (0.20, 0.5)) is False


def test_crossed_line_2_ignores_backward_motion():
    manager = make_manager()
    assert manager.crossed_line_2((0.80, 0.5), (0.70, 0.5)) is False


def test_motion_direction_negative_flips_axis():
    cfg = dict(GEOMETRY_CFG, motion_direction="negative")
    manager = ZoneManager(ZoneGeometry.from_config(cfg))
    # With direction reversed, a raw x of 0.9 (near the physical start for
    # negative-direction travel) should read as an early position (~0.1).
    assert manager.position_along_axis((0.9, 0.5)) == pytest.approx(0.1)
