from dataclasses import replace

import pytest

from bowlfeeder.core.events import EventKey, PassageEvent, TrapEvent, TrapOutcome
from bowlfeeder.core.models import Classification
from bowlfeeder.sensing.virtual_sensor import VirtualSensor


def passage(stamp, event_id="1", classification=Classification.UNKNOWN):
    return PassageEvent(
        EventKey(stamp.run_id, event_id),
        stamp,
        "track-1",
        "outlet",
        "forward",
        classification,
        "annotated-test-v1",
    )


def test_event_replay_does_not_recount_and_unknown_counts(stamp):
    sensor = VirtualSensor("run")
    event = passage(stamp)
    assert sensor.accept((event, event)) == (event,)
    assert sensor.accept((event,)) == ()
    assert sensor.snapshot().unknown == sensor.snapshot().total == 1


def test_same_track_different_passage_events_are_not_collapsed(stamp):
    sensor = VirtualSensor("run")
    sensor.accept((passage(stamp, "first"), passage(stamp, "second", Classification.OK)))
    assert sensor.snapshot().total == 2


def test_conflicting_batch_is_atomic(stamp):
    sensor = VirtualSensor("run")
    event = passage(stamp)
    with pytest.raises(ValueError, match="conflicting"):
        sensor.accept((event, replace(event, classification=Classification.NG)))
    assert sensor.snapshot().total == 0


def test_run_scoping_and_trap_not_a_count(stamp):
    sensor = VirtualSensor("run")
    trap = TrapEvent(
        EventKey("run", "trap"), stamp, "track-1", "zone-1", TrapOutcome.UNRESOLVED, "test-v1"
    )
    sensor.accept((trap,))
    assert sensor.snapshot().total == 0
    with pytest.raises(ValueError, match="another run"):
        sensor.accept((passage(replace(stamp, run_id="other")),))
