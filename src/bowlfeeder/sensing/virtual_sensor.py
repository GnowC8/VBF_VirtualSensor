"""Idempotent confirmed-event projection; no passage or trap inference."""

from bowlfeeder.core.events import EventKey, PassageEvent, SensorEvent
from bowlfeeder.core.models import Classification, CountSnapshot, require_name


class VirtualSensor:
    """One instance per run; event identity, not track identity, deduplicates.

    In-memory only. Replay checkpoints and physical identity recovery are future
    concerns. Throughput needs a declared measurement window first.
    """

    def __init__(self, run_id: str) -> None:
        require_name(run_id, "run_id")
        self._run_id = run_id
        self._seen: dict[EventKey, SensorEvent] = {}
        self._totals = dict.fromkeys(Classification, 0)

    def accept(self, events: tuple[SensorEvent, ...]) -> tuple[SensorEvent, ...]:
        # Validate whole batch before mutating state.
        pending: dict[EventKey, SensorEvent] = {}
        for event in events:
            if event.key.run_id != self._run_id:
                raise ValueError("event belongs to another run")
            previous = pending.get(event.key, self._seen.get(event.key))
            if previous is not None and previous != event:
                raise ValueError("event key reused with conflicting content")
            if previous is None:
                pending[event.key] = event
        for event in pending.values():
            if isinstance(event, PassageEvent):
                self._totals[event.classification] += 1
        self._seen.update(pending)
        return tuple(pending.values())

    def snapshot(self) -> CountSnapshot:
        return CountSnapshot(
            self._run_id,
            self._totals[Classification.OK],
            self._totals[Classification.NG],
            self._totals[Classification.UNKNOWN],
        )
