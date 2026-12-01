"""Disabled observers/correlation for smoke runs; no inferred outcomes."""

from bowlfeeder.core.events import EventCorrelation, PassageEvent, SensorEvent, TrapEvent
from bowlfeeder.core.models import TrackingStep


class DisabledTrapObserver:
    def observe(self, step: TrackingStep) -> tuple[TrapEvent, ...]:
        return ()


class DisabledPassageObserver:
    def observe(self, step: TrackingStep) -> tuple[PassageEvent, ...]:
        return ()


class DisabledCorrelator:
    def correlate(self, events: tuple[SensorEvent, ...]) -> tuple[EventCorrelation, ...]:
        return ()
