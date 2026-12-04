"""Single-run synchronous orchestration; concrete components are injected."""

from dataclasses import dataclass
from time import perf_counter_ns

from bowlfeeder.core.events import EventKey, PassageEvent, SensorEvent, TrapEvent
from bowlfeeder.core.interfaces import (
    Detector,
    EventCorrelator,
    EventSink,
    FrameSource,
    PassageObserver,
    Preprocessor,
    RunControl,
    SensorProjection,
    StepObserver,
    Tracker,
    TrapObserver,
)
from bowlfeeder.core.models import CountSnapshot, FrameStamp, ReadStatus, require_name


@dataclass(frozen=True, slots=True)
class PipelineSummary:
    run_id: str
    frames: int
    timeouts: int
    sequence_gaps: int
    processing_duration_s: float
    elapsed_s: float
    counts: CountSnapshot


def same_timeline(left: FrameStamp, right: FrameStamp) -> bool:
    return (left.run_id, left.session_id, left.source_id, left.timestamp_basis) == (
        right.run_id,
        right.session_id,
        right.source_id,
        right.timestamp_basis,
    )


class Pipeline:
    def __init__(
        self,
        *,
        run_id: str,
        source: FrameSource,
        preprocessor: Preprocessor,
        detector: Detector,
        tracker: Tracker,
        trap_observer: TrapObserver,
        passage_observer: PassageObserver,
        correlator: EventCorrelator,
        sensor: SensorProjection,
        sink: EventSink,
        max_consecutive_timeouts: int = 3,
        step_observer: StepObserver | None = None,
        run_control: RunControl | None = None,
    ) -> None:
        require_name(run_id, "run_id")
        if max_consecutive_timeouts <= 0:
            raise ValueError("max_consecutive_timeouts must be positive")
        self._run_id = run_id
        self._source = source
        self._preprocessor = preprocessor
        self._detector = detector
        self._tracker = tracker
        self._trap = trap_observer
        self._passage = passage_observer
        self._correlator = correlator
        self._sensor = sensor
        self._sink = sink
        self._max_timeouts = max_consecutive_timeouts
        self._step_observer = step_observer
        self._run_control = run_control
        self._used = False

    def run(self) -> PipelineSummary:
        if self._used:
            raise RuntimeError("pipeline instances are single-use; compose fresh run state")
        self._used = True
        frames = timeouts = streak = gaps = processing_ns = 0
        previous: FrameStamp | None = None
        history: dict[EventKey, SensorEvent] = {}
        start_ns = perf_counter_ns()
        try:
            self._source.open()
            while True:
                if self._run_control is not None:
                    if self._run_control.should_stop():
                        break
                    self._run_control.wait_if_paused()
                    if self._run_control.should_stop():
                        break
                result = self._source.read()
                if result.status is ReadStatus.END:
                    break
                if result.status is ReadStatus.TIMEOUT:
                    timeouts += 1
                    streak += 1
                    if streak >= self._max_timeouts:
                        raise TimeoutError("source exceeded consecutive timeout limit")
                    continue
                streak = 0
                frame = result.packet
                if frame is None:
                    raise ValueError("FRAME read has no packet")
                stamp = frame.stamp
                if stamp.run_id != self._run_id:
                    raise ValueError("source frame belongs to another run")
                if previous is not None:
                    if (
                        not same_timeline(previous, stamp)
                        or stamp.sequence <= previous.sequence
                        or stamp.source_time_s < previous.source_time_s
                    ):
                        raise ValueError("source timeline changed or moved backwards")
                    gaps += stamp.sequence - previous.sequence - 1
                previous = stamp
                processing_start = perf_counter_ns()
                prepared = self._preprocessor.process(frame)
                if prepared.stamp != stamp:
                    raise ValueError("preprocessor changed source timestamp/identity")
                old, new = frame.geometry, prepared.geometry
                if new.transforms[: len(old.transforms)] != old.transforms or (
                    new != old and new.transforms == old.transforms
                ):
                    raise ValueError("preprocessor must record ordered geometry transformations")
                detections = self._detector.detect(prepared)
                if detections.stamp != stamp or detections.geometry != prepared.geometry:
                    raise ValueError("detector changed frame identity or analysis geometry")
                step = self._tracker.update(detections)
                if step.stamp != stamp or step.geometry != detections.geometry:
                    raise ValueError("tracker changed frame identity or analysis geometry")
                # Both observers receive the exact same immutable tracking step.
                events: tuple[SensorEvent, ...] = (
                    *self._trap.observe(step),
                    *self._passage.observe(step),
                )
                pending: dict[EventKey, SensorEvent] = {}
                for event in events:
                    if (
                        not same_timeline(stamp, event.stamp)
                        or event.stamp.sequence > stamp.sequence
                        or event.stamp.source_time_s > stamp.source_time_s
                    ):
                        raise ValueError("observer emitted an event outside the current timeline")
                    previous_event = pending.get(event.key, history.get(event.key))
                    if previous_event is not None and previous_event != event:
                        raise ValueError("event key reused with conflicting content")
                    if previous_event is None:
                        pending[event.key] = event
                new_events = tuple(pending.values())
                correlations = self._correlator.correlate(new_events)
                for link in correlations:
                    if not isinstance(
                        pending.get(link.passage, history.get(link.passage)), PassageEvent
                    ) or not isinstance(pending.get(link.trap, history.get(link.trap)), TrapEvent):
                        raise ValueError(
                            "correlation references missing or incorrectly typed events"
                        )
                accepted = self._sensor.accept(new_events)
                history.update((event.key, event) for event in accepted)
                frame_processing_ns = perf_counter_ns() - processing_start
                processing_ns += frame_processing_ns
                frames += 1
                self._sink.write(accepted, correlations)
                if self._step_observer is not None:
                    timing = getattr(self._step_observer, "on_processing_duration", None)
                    if timing is not None:
                        timing(frame_processing_ns / 1e9)
                    self._step_observer.on_step(
                        prepared,
                        detections,
                        step,
                        accepted,
                        correlations,
                        self._sensor.snapshot(),
                    )
        finally:
            self._source.close()
        return PipelineSummary(
            self._run_id,
            frames,
            timeouts,
            gaps,
            processing_ns / 1e9,
            (perf_counter_ns() - start_ns) / 1e9,
            self._sensor.snapshot(),
        )
