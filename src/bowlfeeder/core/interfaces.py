"""Independent orchestration interfaces; no algorithm or SDK imports."""

from typing import Protocol

from bowlfeeder.core.events import EventCorrelation, PassageEvent, SensorEvent, TrapEvent
from bowlfeeder.core.models import CountSnapshot, Detections, FramePacket, FrameRead, TrackingStep


class FrameSource(Protocol):
    """One owner opens/reads/closes; close tolerates partial open and repeats.

    read returns owned pixels, timeout or EOF; device/I/O faults raise.
    Implementations use bounded waits and declare the timestamp basis.
    """

    def open(self) -> None: ...
    def read(self) -> FrameRead: ...
    def close(self) -> None: ...


class Preprocessor(Protocol):
    """Preserve stamp; record ordered transforms in output geometry."""

    def process(self, frame: FramePacket) -> FramePacket: ...


class Detector(Protocol):
    def detect(self, frame: FramePacket) -> Detections: ...


class Tracker(Protocol):
    """Fresh per run; observed/predicted facts, not mutable filter internals."""

    def update(self, detections: Detections) -> TrackingStep: ...


class TrapObserver(Protocol):
    def observe(self, step: TrackingStep) -> tuple[TrapEvent, ...]: ...


class PassageObserver(Protocol):
    def observe(self, step: TrackingStep) -> tuple[PassageEvent, ...]: ...


class EventCorrelator(Protocol):
    def correlate(self, events: tuple[SensorEvent, ...]) -> tuple[EventCorrelation, ...]: ...


class EventSink(Protocol):
    """Receives established facts; persistence does not decide outcomes."""

    def write(
        self, events: tuple[SensorEvent, ...], correlations: tuple[EventCorrelation, ...]
    ) -> None: ...


class SensorProjection(Protocol):
    def accept(self, events: tuple[SensorEvent, ...]) -> tuple[SensorEvent, ...]: ...
    def snapshot(self) -> CountSnapshot: ...


class StepObserver(Protocol):
    """Read-only per-frame tap; must not mutate pipeline state or timing."""

    def on_step(
        self,
        frame: FramePacket,
        detections: Detections,
        step: TrackingStep,
        events: tuple[SensorEvent, ...],
        correlations: tuple[EventCorrelation, ...],
        counts: CountSnapshot,
    ) -> None: ...


class RunControl(Protocol):
    """Cooperative pause/stop gate checked between frames by Pipeline."""

    def should_stop(self) -> bool: ...
    def wait_if_paused(self) -> None: ...
