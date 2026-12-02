import logging
from dataclasses import replace

import pytest

from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.core.events import EventCorrelation, EventKey, PassageEvent, TrapEvent, TrapOutcome
from bowlfeeder.core.models import (
    Classification,
    FrameGeometry,
    FrameRead,
    ReadStatus,
)
from bowlfeeder.main import compose
from bowlfeeder.sensing.smoke import DisabledCorrelator
from bowlfeeder.sensing.virtual_sensor import VirtualSensor
from bowlfeeder.vision.smoke import EmptyDetector, EmptyTracker, IdentityPreprocessor


class Source:
    def __init__(self, reads, fail_open=False):
        self.reads = iter(reads)
        self.closed = False
        self.fail_open = fail_open

    def open(self):
        if self.fail_open:
            raise OSError("partial open failed")

    def read(self):
        result = next(self.reads)
        if isinstance(result, Exception):
            raise result
        return result

    def close(self):
        self.closed = True


class Trap:
    def __init__(self):
        self.steps = []

    def observe(self, step):
        self.steps.append(step)
        return (
            TrapEvent(
                EventKey(step.stamp.run_id, "trap"),
                step.stamp,
                "1",
                "zone-1",
                TrapOutcome.UNRESOLVED,
                "test-v1",
            ),
        )


class Passage:
    def __init__(self):
        self.steps = []

    def observe(self, step):
        self.steps.append(step)
        return (
            PassageEvent(
                EventKey(step.stamp.run_id, "passage"),
                step.stamp,
                "1",
                "zone-2",
                "forward",
                Classification.UNKNOWN,
                "test-v1",
            ),
        )


class Sink:
    def __init__(self):
        self.events = []

    def write(self, events, correlations):
        self.events.extend(events)


def pipeline(source, **overrides):
    components = dict(
        run_id="run",
        source=source,
        preprocessor=IdentityPreprocessor(),
        detector=EmptyDetector(),
        tracker=EmptyTracker(),
        trap_observer=Trap(),
        passage_observer=Passage(),
        correlator=DisabledCorrelator(),
        sensor=VirtualSensor("run"),
        sink=Sink(),
    )
    components.update(overrides)
    return Pipeline(**components)


def test_observers_receive_same_step_and_independent_state(frame):
    source = Source([FrameRead(ReadStatus.FRAME, frame), FrameRead(ReadStatus.END)])
    trap, passage, sink = Trap(), Passage(), Sink()
    result = pipeline(source, trap_observer=trap, passage_observer=passage, sink=sink).run()
    assert trap.steps[0] is passage.steps[0]
    assert trap.steps is not passage.steps
    assert len(sink.events) == 2
    assert result.frames == result.counts.unknown == 1
    assert source.closed


def test_correlation_precedes_projection(frame):
    order = []

    class Correlator:
        def correlate(self, events):
            order.append("correlation")
            return (
                EventCorrelation(EventKey("run", "passage"), EventKey("run", "trap"), "test-v1"),
            )

    class Sensor(VirtualSensor):
        def accept(self, events):
            order.append("projection")
            return super().accept(events)

    source = Source([FrameRead(ReadStatus.FRAME, frame), FrameRead(ReadStatus.END)])
    result = pipeline(source, correlator=Correlator(), sensor=Sensor("run")).run()
    assert order == ["correlation", "projection"]
    assert result.counts.total == 1


def test_invalid_correlation_does_not_change_count(frame):
    class Correlator:
        def correlate(self, events):
            return (
                EventCorrelation(EventKey("run", "missing"), EventKey("run", "trap"), "test-v1"),
            )

    sensor = VirtualSensor("run")
    source = Source([FrameRead(ReadStatus.FRAME, frame)])
    with pytest.raises(ValueError, match="correlation references"):
        pipeline(source, correlator=Correlator(), sensor=sensor).run()
    assert sensor.snapshot().total == 0
    assert source.closed


@pytest.mark.parametrize(
    "fail_open,reads",
    [
        (True, []),
        (False, [OSError("read failed")]),
        (False, [FrameRead(ReadStatus.TIMEOUT)] * 3),
    ],
)
def test_source_cleanup_on_open_read_or_timeout_failure(fail_open, reads):
    source = Source(reads, fail_open=fail_open)
    with pytest.raises((OSError, TimeoutError)):
        pipeline(source).run()
    assert source.closed


def test_timeout_not_eof_and_sequence_gap_not_a_count(frame):
    second = replace(frame, stamp=replace(frame.stamp, sequence=3, source_time_s=0.1))
    source = Source(
        [
            FrameRead(ReadStatus.TIMEOUT),
            FrameRead(ReadStatus.FRAME, frame),
            FrameRead(ReadStatus.FRAME, second),
            FrameRead(ReadStatus.END),
        ]
    )
    # Silent observers avoid deliberately reusing test event IDs across frames.
    from bowlfeeder.sensing.smoke import DisabledPassageObserver, DisabledTrapObserver

    instance = pipeline(
        source, trap_observer=DisabledTrapObserver(), passage_observer=DisabledPassageObserver()
    )
    result = instance.run()
    assert (result.frames, result.timeouts, result.sequence_gaps, result.counts.total) == (
        2,
        1,
        2,
        0,
    )
    with pytest.raises(RuntimeError, match="single-use"):
        instance.run()


def test_backwards_or_changed_timeline_is_rejected(frame):
    source = Source([FrameRead(ReadStatus.FRAME, frame), FrameRead(ReadStatus.FRAME, frame)])
    with pytest.raises(ValueError, match="timeline"):
        pipeline(source).run()
    assert source.closed


def test_unrecorded_resize_is_rejected(frame):
    class BadResize:
        def process(self, value):
            geometry = FrameGeometry(1, 1, value.geometry.pixel_format)
            return replace(value, geometry=geometry, pixels=bytes(3))

    source = Source([FrameRead(ReadStatus.FRAME, frame)])
    with pytest.raises(ValueError, match="transformations"):
        pipeline(source, preprocessor=BadResize()).run()
    assert source.closed


def test_processing_failure_still_closes_source(frame):
    class BrokenDetector:
        def detect(self, value):
            raise RuntimeError("inference failed")

    source = Source([FrameRead(ReadStatus.FRAME, frame)])
    with pytest.raises(RuntimeError, match="inference failed"):
        pipeline(source, detector=BrokenDetector()).run()
    assert source.closed


def test_composed_synthetic_pipeline_has_no_scientific_predictions():
    from bowlfeeder.application.runtime import RunConfig, SyntheticSourceConfig
    from bowlfeeder.core.models import PixelFormat

    config = RunConfig(
        source=SyntheticSourceConfig(2, 2, PixelFormat.BGR8, 5, 25.0),
    )
    result = compose(config, "test-run", logging.Logger("test")).run()
    assert result.frames == 5
    assert result.counts.total == 0
    assert result.processing_duration_s >= 0
    assert result.elapsed_s >= result.processing_duration_s


def test_step_observer_and_run_control_exclude_observer_overhead_and_stop(frame):
    from time import sleep

    from bowlfeeder.sensing.smoke import DisabledPassageObserver, DisabledTrapObserver

    frames = [
        replace(frame, stamp=replace(frame.stamp, sequence=i, source_time_s=i * 0.1))
        for i in range(3)
    ]
    source = Source([FrameRead(ReadStatus.FRAME, f) for f in frames])
    observed_sequences: list[int] = []

    class TapAndStop:
        def should_stop(self) -> bool:
            return len(observed_sequences) >= 2

        def wait_if_paused(self) -> None:
            pass

        def on_step(self, frame, detections, step, events, correlations, counts) -> None:
            sleep(0.02)
            observed_sequences.append(frame.stamp.sequence)

    tap = TapAndStop()
    summary = pipeline(
        source,
        trap_observer=DisabledTrapObserver(),
        passage_observer=DisabledPassageObserver(),
        step_observer=tap,
        run_control=tap,
    ).run()
    assert observed_sequences == [0, 1]
    assert summary.frames == 2
    assert source.closed
    assert summary.elapsed_s >= 0.03
    assert summary.processing_duration_s < 0.02
