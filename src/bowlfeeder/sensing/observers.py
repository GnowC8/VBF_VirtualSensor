"""Line-crossing passage observer, mechanical trap zone observer, and track correlator."""

from dataclasses import dataclass

from bowlfeeder.core.events import (
    EventCorrelation,
    EventKey,
    PassageEvent,
    SensorEvent,
    TrapEvent,
    TrapOutcome,
)
from bowlfeeder.core.models import BoundingBox, Evidence, FrameStamp, TrackingStep, require_name


def _center(box: BoundingBox) -> tuple[float, float]:
    return ((box.x_min + box.x_max) * 0.5, (box.y_min + box.y_max) * 0.5)


class LinePassageObserver:
    """Confirms object crossings over a configured 1D line boundary."""

    def __init__(
        self,
        *,
        boundary_id: str = "outlet",
        axis: str = "x",
        position: float,
        direction: str = "forward",
        require_observed: bool = True,
        policy_version: str = "line-passage-v1",
    ) -> None:
        require_name(boundary_id, "boundary_id")
        require_name(policy_version, "policy_version")
        if axis not in ("x", "y"):
            raise ValueError("axis must be 'x' or 'y'")
        if direction not in ("forward", "backward"):
            raise ValueError("direction must be 'forward' or 'backward'")
        if not 0.0 <= position < float("inf"):
            raise ValueError("position must be finite and nonnegative")
        self._boundary_id = boundary_id
        self._axis = axis
        self._position = float(position)
        self._direction = direction
        self._require_observed = bool(require_observed)
        self._policy_version = policy_version
        self._last_coord: dict[str, float] = {}
        self._counted_tracks: set[str] = set()
        self._counter = 0

    def observe(self, step: TrackingStep) -> tuple[PassageEvent, ...]:
        events: list[PassageEvent] = []
        for track in step.tracks:
            cx, cy = _center(track.box)
            coord = cx if self._axis == "x" else cy
            prev = self._last_coord.get(track.track_id)
            self._last_coord[track.track_id] = coord
            if prev is None or track.track_id in self._counted_tracks:
                continue
            if self._require_observed and track.evidence is not Evidence.OBSERVED:
                continue
            crossed_forward = prev < self._position <= coord
            crossed_backward = prev > self._position >= coord
            if (self._direction == "forward" and crossed_forward) or (
                self._direction == "backward" and crossed_backward
            ):
                self._counted_tracks.add(track.track_id)
                self._counter += 1
                key = EventKey(step.stamp.run_id, f"passage-{self._boundary_id}-{self._counter}")
                events.append(
                    PassageEvent(
                        key=key,
                        stamp=step.stamp,
                        track_id=track.track_id,
                        boundary_id=self._boundary_id,
                        direction=self._direction,
                        classification=track.classification,
                        policy_version=self._policy_version,
                    )
                )
        return tuple(events)


@dataclass
class _TrapTrackRecord:
    last_stamp: FrameStamp
    last_box: BoundingBox
    last_evidence: Evidence
    missing_steps: int = 0
    resolved: bool = False


class ZoneTrapObserver:
    """Observes part trajectories through a rectangular mechanical trap zone.

    Outcomes:
    - PASSED: Track entered the trap zone and was later observed downstream of the exit side.
    - REJECTED: Track entered the trap zone and was observed exiting via the rejection side.
    - UNRESOLVED: Track entered the trap zone and disappeared for longer than
      `unresolved_timeout_frames` without observed exit. Disappearance never implies rejection.
    """

    def __init__(
        self,
        *,
        trap_id: str = "trap-1",
        x_min: float,
        y_min: float,
        x_max: float,
        y_max: float,
        pass_direction: str = "forward",
        unresolved_timeout_frames: int = 5,
        policy_version: str = "zone-trap-v1",
    ) -> None:
        require_name(trap_id, "trap_id")
        require_name(policy_version, "policy_version")
        self._zone = BoundingBox(x_min, y_min, x_max, y_max)
        if pass_direction not in ("forward", "backward"):
            raise ValueError("pass_direction must be 'forward' or 'backward'")
        if type(unresolved_timeout_frames) is not int or unresolved_timeout_frames < 1:
            raise ValueError("unresolved_timeout_frames must be a positive integer")
        self._trap_id = trap_id
        self._pass_direction = pass_direction
        self._timeout = unresolved_timeout_frames
        self._policy_version = policy_version
        self._active: dict[str, _TrapTrackRecord] = {}
        self._counter = 0

    def _inside(self, cx: float, cy: float) -> bool:
        return (
            self._zone.x_min <= cx <= self._zone.x_max
            and self._zone.y_min <= cy <= self._zone.y_max
        )

    def _emit(self, stamp: FrameStamp, track_id: str, outcome: TrapOutcome) -> TrapEvent:
        self._counter += 1
        return TrapEvent(
            key=EventKey(stamp.run_id, f"trap-{self._trap_id}-{self._counter}"),
            stamp=stamp,
            track_id=track_id,
            trap_id=self._trap_id,
            outcome=outcome,
            policy_version=self._policy_version,
        )

    def observe(self, step: TrackingStep) -> tuple[TrapEvent, ...]:
        events: list[TrapEvent] = []
        seen_ids: set[str] = set()

        for track in step.tracks:
            cx, cy = _center(track.box)
            inside = self._inside(cx, cy)
            rec = self._active.get(track.track_id)

            if inside and track.evidence is Evidence.OBSERVED:
                seen_ids.add(track.track_id)
                if rec is None:
                    self._active[track.track_id] = _TrapTrackRecord(
                        last_stamp=step.stamp,
                        last_box=track.box,
                        last_evidence=track.evidence,
                    )
                elif not rec.resolved:
                    rec.last_stamp = step.stamp
                    rec.last_box = track.box
                    rec.last_evidence = track.evidence
                    rec.missing_steps = 0
            elif rec is not None and not rec.resolved:
                if track.evidence is Evidence.OBSERVED:
                    seen_ids.add(track.track_id)
                    passed = (
                        cx > self._zone.x_max
                        if self._pass_direction == "forward"
                        else cx < self._zone.x_min
                    )
                    rejected = cy < self._zone.y_min or cy > self._zone.y_max
                    if passed:
                        rec.resolved = True
                        events.append(self._emit(step.stamp, track.track_id, TrapOutcome.PASSED))
                    elif rejected:
                        rec.resolved = True
                        events.append(self._emit(step.stamp, track.track_id, TrapOutcome.REJECTED))

        for track_id, rec in list(self._active.items()):
            if rec.resolved or track_id in seen_ids:
                continue
            rec.missing_steps += 1
            if rec.missing_steps >= self._timeout:
                rec.resolved = True
                events.append(self._emit(step.stamp, track_id, TrapOutcome.UNRESOLVED))

        return tuple(events)


class TrackEventCorrelator:
    """Links confirmed PassageEvents with preceding TrapEvents on the same track_id."""

    def __init__(self, *, policy_version: str = "track-correlator-v1") -> None:
        require_name(policy_version, "policy_version")
        self._policy_version = policy_version
        self._trap_by_track: dict[str, EventKey] = {}
        self._linked_passages: set[EventKey] = set()

    def correlate(self, events: tuple[SensorEvent, ...]) -> tuple[EventCorrelation, ...]:
        correlations: list[EventCorrelation] = []
        for event in events:
            if isinstance(event, TrapEvent):
                self._trap_by_track[event.track_id] = event.key
        for event in events:
            if isinstance(event, PassageEvent) and event.key not in self._linked_passages:
                trap_key = self._trap_by_track.get(event.track_id)
                if trap_key is not None:
                    self._linked_passages.add(event.key)
                    correlations.append(
                        EventCorrelation(
                            passage=event.key,
                            trap=trap_key,
                            policy_version=self._policy_version,
                        )
                    )
        return tuple(correlations)
