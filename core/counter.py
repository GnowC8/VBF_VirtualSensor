"""Zone-based + line-crossing counting logic — see docs/algorithm.md.

- At line_1: latch NG/OK once per track ID (config: counting.latch_decision_once),
  emit a reject-trigger request if NG.
- In zone_2: use Kalman velocity to schedule the nozzle fire time
  (t_ETA = s_remaining / v; fire when t_ETA matches the total configured delay).
- At zone_3 entry: OK part -> count += 1 (config: counting.count_at).

Zone 3 is where the design fixes the count point; when reporting results,
classification errors and timing errors must be attributed separately (see
docs/algorithm.md "Error attribution") rather than folded into one count.

TODO: implement using core/zone_manager.py + core/tracker.py + core/kalman.py.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.pipeline_result import CountEvent
from core.tracker import Track
from core.zone_manager import ZoneManager


@dataclass
class RejectTriggerRequest:
    track_id: int
    fire_at_timestamp_s: float


class Counter:
    def __init__(self, zone_manager: ZoneManager, latch_decision_once: bool) -> None:
        self._zone_manager = zone_manager
        self._latch_decision_once = latch_decision_once
        self._total_count = 0
        self._count_by_orientation: dict[str, int] = {}

    def update(
        self, tracks: list[Track], orientations: dict[int, str], now_s: float
    ) -> tuple[list[CountEvent], list[RejectTriggerRequest]]:
        """Advance counting/timing state for the current frame.

        Returns (new_count_events, new_reject_trigger_requests).
        """
        raise NotImplementedError("TODO: implement zone/line counting + nozzle timing")
