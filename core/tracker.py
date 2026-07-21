"""Multi-object tracking using per-track Kalman filters.

Assigns stable track IDs, associates new detections to existing tracks by
distance (config: tracking.association.max_match_distance_px), and keeps a
track alive through brief YOLO misses (config:
tracking.kalman.max_missed_frames) — this matters because vibration on the
bowl-feeder track can cause a single part to be dropped for a frame or two,
which would otherwise register as a spurious double-count.

TODO: implement association + track lifecycle on top of core/kalman.py.
"""
from __future__ import annotations

from core.kalman import ConstantVelocityKalmanFilter
from core.postfilter import RawDetection


class Track:
    def __init__(self, track_id: int, kalman: ConstantVelocityKalmanFilter) -> None:
        self.track_id = track_id
        self.kalman = kalman
        self.missed_frames = 0


class Tracker:
    def __init__(self, max_missed_frames: int, max_match_distance_px: float) -> None:
        self._max_missed_frames = max_missed_frames
        self._max_match_distance_px = max_match_distance_px
        self._tracks: dict[int, Track] = {}
        self._next_id = 0

    def update(self, detections: list[RawDetection]) -> list[Track]:
        """Associate detections to existing tracks, spawn new tracks for
        unmatched detections, and drop tracks that exceeded max_missed_frames.
        Returns the current list of active tracks.
        """
        raise NotImplementedError("TODO: implement detection-to-track association")
