"""Orientation decision from YOLO class + majority voting across frames.

A single frame's classification is noisy, so votes accumulate per track ID
until config: orientation.min_votes is reached, then the decision is latched
at config: orientation.decision_point (zone1) — see docs/algorithm.md.

TODO: implement vote accumulation and latch-once semantics.
"""
from __future__ import annotations

from collections import Counter


class OrientationVoter:
    def __init__(self, min_votes: int) -> None:
        self._min_votes = min_votes
        self._votes: dict[int, Counter[str]] = {}
        self._decided: dict[int, str] = {}

    def add_vote(self, track_id: int, class_label: str) -> None:
        """Record one frame's classification for a track."""
        raise NotImplementedError("TODO: accumulate votes per track_id")

    def decision_for(self, track_id: int) -> str | None:
        """Return the majority-vote orientation once min_votes is reached,
        else None. Once decided, the result is latched (never changes).
        """
        raise NotImplementedError("TODO: implement majority vote + latch")
