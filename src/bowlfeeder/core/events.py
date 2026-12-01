"""Facts with run-scoped event identity and explicit policy provenance."""

from dataclasses import dataclass
from enum import StrEnum

from bowlfeeder.core.models import Classification, FrameStamp, require_name


class TrapOutcome(StrEnum):
    PASSED = "passed"
    REJECTED = "rejected"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class EventKey:
    run_id: str
    event_id: str

    def __post_init__(self) -> None:
        require_name(self.run_id, "run_id")
        require_name(self.event_id, "event_id")


@dataclass(frozen=True, slots=True)
class PassageEvent:
    """Confirmed crossing; candidates must not be emitted as this type."""

    key: EventKey
    stamp: FrameStamp
    track_id: str
    boundary_id: str
    direction: str
    classification: Classification
    policy_version: str

    def __post_init__(self) -> None:
        if self.key.run_id != self.stamp.run_id:
            raise ValueError("event identity and timestamp must belong to the same run")
        for name in ("track_id", "boundary_id", "direction", "policy_version"):
            require_name(getattr(self, name), name)
        if not isinstance(self.classification, Classification):
            raise ValueError("invalid classification")


@dataclass(frozen=True, slots=True)
class TrapEvent:
    key: EventKey
    stamp: FrameStamp
    track_id: str
    trap_id: str
    outcome: TrapOutcome
    policy_version: str

    def __post_init__(self) -> None:
        if self.key.run_id != self.stamp.run_id:
            raise ValueError("event identity and timestamp must belong to the same run")
        for name in ("track_id", "trap_id", "policy_version"):
            require_name(getattr(self, name), name)
        if not isinstance(self.outcome, TrapOutcome):
            raise ValueError("invalid trap outcome")


SensorEvent = PassageEvent | TrapEvent


@dataclass(frozen=True, slots=True)
class EventCorrelation:
    """Association hypothesis, not guaranteed physical identity."""

    passage: EventKey
    trap: EventKey
    policy_version: str

    def __post_init__(self) -> None:
        if self.passage.run_id != self.trap.run_id or self.passage == self.trap:
            raise ValueError("correlation requires distinct events from one run")
        require_name(self.policy_version, "policy_version")
