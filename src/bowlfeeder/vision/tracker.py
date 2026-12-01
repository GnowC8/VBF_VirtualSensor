"""Multi-object IoU + constant-velocity tracker with observed/predicted evidence."""

from collections import Counter
from dataclasses import dataclass, field

from bowlfeeder.core.models import (
    BoundingBox,
    Classification,
    Detection,
    Detections,
    Evidence,
    FrameGeometry,
    TrackingStep,
    TrackObservation,
)


def _iou(a: BoundingBox, b: BoundingBox) -> float:
    ix1 = max(a.x_min, b.x_min)
    iy1 = max(a.y_min, b.y_min)
    ix2 = min(a.x_max, b.x_max)
    iy2 = min(a.y_max, b.y_max)
    if ix1 >= ix2 or iy1 >= iy2:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = (a.x_max - a.x_min) * (a.y_max - a.y_min)
    area_b = (b.x_max - b.x_min) * (b.y_max - b.y_min)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _center(box: BoundingBox) -> tuple[float, float]:
    return ((box.x_min + box.x_max) * 0.5, (box.y_min + box.y_max) * 0.5)


def _shift_and_clamp(
    box: BoundingBox, dx: float, dy: float, geometry: FrameGeometry
) -> BoundingBox | None:
    x1 = max(0.0, min(box.x_min + dx, float(geometry.width)))
    y1 = max(0.0, min(box.y_min + dy, float(geometry.height)))
    x2 = max(0.0, min(box.x_max + dx, float(geometry.width)))
    y2 = max(0.0, min(box.y_max + dy, float(geometry.height)))
    if x1 >= x2 or y1 >= y2:
        return None
    return BoundingBox(x1, y1, x2, y2)


@dataclass
class _TrackState:
    track_id: str
    box: BoundingBox
    vx: float = 0.0
    vy: float = 0.0
    missed: int = 0
    votes: Counter = field(default_factory=Counter)

    def majority_classification(self, min_votes: int) -> Classification:
        total = sum(self.votes.values())
        if total < min_votes or not self.votes:
            return Classification.UNKNOWN
        best, _ = self.votes.most_common(1)[0]
        return best


class IoUTracker:
    """Associates detections across frames and distinguishes observed vs predicted state."""

    def __init__(
        self,
        *,
        iou_threshold: float = 0.2,
        max_missed_frames: int = 5,
        min_classification_votes: int = 1,
        label_map: dict[str, Classification] | None = None,
    ) -> None:
        if not 0.0 <= iou_threshold <= 1.0:
            raise ValueError("iou_threshold must be between 0 and 1")
        if type(max_missed_frames) is not int or max_missed_frames < 0:
            raise ValueError("max_missed_frames must be a nonnegative integer")
        if type(min_classification_votes) is not int or min_classification_votes < 1:
            raise ValueError("min_classification_votes must be a positive integer")
        self._iou_threshold = float(iou_threshold)
        self._max_missed = max_missed_frames
        self._min_votes = min_classification_votes
        self._label_map = dict(label_map) if label_map is not None else {
            "ok": Classification.OK,
            "ng": Classification.NG,
            "good": Classification.OK,
            "bad": Classification.NG,
        }
        self._tracks: dict[str, _TrackState] = {}
        self._next_id = 1

    def _classify_label(self, label: str) -> Classification:
        key = label.strip().lower()
        return self._label_map.get(key, self._label_map.get(label, Classification.UNKNOWN))

    def update(self, detections: Detections) -> TrackingStep:
        geom = detections.geometry
        det_items: tuple[Detection, ...] = detections.items

        # Predict new positions for existing tracks before matching.
        predicted_boxes: dict[str, BoundingBox] = {}
        for tid, state in self._tracks.items():
            shifted = _shift_and_clamp(state.box, state.vx, state.vy, geom)
            predicted_boxes[tid] = shifted if shifted is not None else state.box

        # Compute candidate pairs (iou, track_id, det_index).
        candidates: list[tuple[float, str, int]] = []
        for tid, pred_box in predicted_boxes.items():
            for idx, det in enumerate(det_items):
                score = _iou(pred_box, det.box)
                if score >= self._iou_threshold:
                    candidates.append((score, tid, idx))
        candidates.sort(key=lambda item: item[0], reverse=True)

        matched_tracks: set[str] = set()
        matched_dets: set[int] = set()
        observations: list[TrackObservation] = []

        for _, tid, idx in candidates:
            if tid in matched_tracks or idx in matched_dets:
                continue
            matched_tracks.add(tid)
            matched_dets.add(idx)
            state = self._tracks[tid]
            det = det_items[idx]
            old_cx, old_cy = _center(state.box)
            new_cx, new_cy = _center(det.box)
            state.vx = 0.5 * state.vx + 0.5 * (new_cx - old_cx)
            state.vy = 0.5 * state.vy + 0.5 * (new_cy - old_cy)
            state.box = det.box
            state.missed = 0
            cls = self._classify_label(det.model_label)
            if cls is not Classification.UNKNOWN:
                state.votes[cls] += 1
            observations.append(
                TrackObservation(
                    track_id=tid,
                    box=state.box,
                    evidence=Evidence.OBSERVED,
                    classification=state.majority_classification(self._min_votes),
                )
            )

        # Coast unmatched tracks up to max_missed_frames with Evidence.PREDICTED.
        expired: list[str] = []
        for tid, state in self._tracks.items():
            if tid in matched_tracks:
                continue
            state.missed += 1
            if state.missed > self._max_missed:
                expired.append(tid)
                continue
            shifted = _shift_and_clamp(state.box, state.vx, state.vy, geom)
            if shifted is None:
                expired.append(tid)
                continue
            state.box = shifted
            observations.append(
                TrackObservation(
                    track_id=tid,
                    box=state.box,
                    evidence=Evidence.PREDICTED,
                    classification=state.majority_classification(self._min_votes),
                )
            )
        for tid in expired:
            del self._tracks[tid]

        # Spawn new tracks for unmatched detections.
        for idx, det in enumerate(det_items):
            if idx in matched_dets:
                continue
            tid = f"t{self._next_id}"
            self._next_id += 1
            state = _TrackState(track_id=tid, box=det.box)
            cls = self._classify_label(det.model_label)
            if cls is not Classification.UNKNOWN:
                state.votes[cls] += 1
            self._tracks[tid] = state
            observations.append(
                TrackObservation(
                    track_id=tid,
                    box=det.box,
                    evidence=Evidence.OBSERVED,
                    classification=state.majority_classification(self._min_votes),
                )
            )

        observations.sort(
            key=lambda obs: int(obs.track_id[1:]) if obs.track_id[1:].isdigit() else 0
        )
        return TrackingStep(detections.stamp, geom, tuple(observations))
