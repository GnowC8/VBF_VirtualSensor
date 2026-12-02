from pathlib import Path
from types import SimpleNamespace as NS

from bowlfeeder.acquisition.video_source import VideoFileSource
from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.application.runtime import load_config
from bowlfeeder.core.events import TrapOutcome
from bowlfeeder.core.models import (
    BoundingBox,
    Classification,
    Detection,
    Detections,
    Evidence,
    FrameGeometry,
    FramePacket,
    FrameRead,
    FrameStamp,
    PixelFormat,
    ReadStatus,
    TimestampBasis,
)
from bowlfeeder.sensing.observers import (
    LinePassageObserver,
    TrackEventCorrelator,
    ZoneTrapObserver,
)
from bowlfeeder.sensing.virtual_sensor import VirtualSensor
from bowlfeeder.vision.detector import YoloDetector
from bowlfeeder.vision.preprocessor import RoiCropPreprocessor
from bowlfeeder.vision.tracker import IoUTracker


def make_stamp(seq: int) -> FrameStamp:
    return FrameStamp(
        "run-1", "sess-1", "src-1", seq, seq * 0.02, TimestampBasis.SYNTHETIC, seq + 1
    )


def test_roi_crop_preprocessor_records_transform_and_slices_bytes():
    geom = FrameGeometry(4, 4, PixelFormat.MONO8)
    pixels = bytes(range(16))
    pkt = FramePacket(make_stamp(0), geom, pixels)
    crop = RoiCropPreprocessor(1, 1, 3, 3)
    out = crop.process(pkt)
    assert out.geometry.width == 2
    assert out.geometry.height == 2
    assert out.geometry.transforms == ("crop:1,1,3,3",)
    assert out.pixels == bytes([5, 6, 9, 10])


def test_yolo_detector_with_mock_model():
    class FakeBoxes:
        def __init__(self):
            self.xyxy = NS(tolist=lambda: [[-5.0, 2.0, 20.0, 15.0], [2.0, 2.0, 8.0, 8.0]])
            self.conf = NS(tolist=lambda: [0.95, 0.80])
            self.cls = NS(tolist=lambda: [0, 1])

        def __len__(self):
            return 2

    class FakeModel:
        names = {0: "ok", 1: "ng"}

        def predict(self, image, **kwargs):
            return [NS(boxes=FakeBoxes(), names=self.names)]

    geom = FrameGeometry(16, 16, PixelFormat.BGR8)
    pkt = FramePacket(make_stamp(0), geom, bytes(16 * 16 * 3))
    detector = YoloDetector("unused.pt", model=FakeModel())
    dets = detector.detect(pkt)
    assert len(dets.items) == 2
    assert dets.items[0].box == BoundingBox(0.0, 2.0, 16.0, 15.0)
    assert dets.items[0].model_label == "ok"
    assert dets.items[1].model_label == "ng"


def test_iou_tracker_tracks_coasts_and_classifies():
    geom = FrameGeometry(100, 100, PixelFormat.BGR8)
    tracker = IoUTracker(iou_threshold=0.2, max_missed_frames=2, min_classification_votes=1)

    # Frame 0: spawn track
    d0 = Detections(make_stamp(0), geom, (Detection(BoundingBox(10, 10, 30, 30), 0.9, "ok"),))
    s0 = tracker.update(d0)
    assert len(s0.tracks) == 1
    assert s0.tracks[0].track_id == "t1"
    assert s0.tracks[0].evidence is Evidence.OBSERVED
    assert s0.tracks[0].classification is Classification.OK

    # Frame 1: move slightly right
    d1 = Detections(make_stamp(1), geom, (Detection(BoundingBox(15, 10, 35, 30), 0.9, "ok"),))
    s1 = tracker.update(d1)
    assert len(s1.tracks) == 1
    assert s1.tracks[0].track_id == "t1"
    assert s1.tracks[0].evidence is Evidence.OBSERVED

    # Frame 2: detection missed -> predicted state
    d2 = Detections(make_stamp(2), geom, ())
    s2 = tracker.update(d2)
    assert len(s2.tracks) == 1
    assert s2.tracks[0].track_id == "t1"
    assert s2.tracks[0].evidence is Evidence.PREDICTED


def test_end_to_end_pipeline_with_trap_passage_and_correlator():
    geom = FrameGeometry(100, 100, PixelFormat.BGR8)
    frames = [FramePacket(make_stamp(i), geom, bytes(100 * 100 * 3)) for i in range(4)]

    class SequenceSource:
        def __init__(self):
            self._it = iter(
                [FrameRead(ReadStatus.FRAME, f) for f in frames] + [FrameRead(ReadStatus.END)]
            )

        def open(self):
            pass

        def read(self):
            return next(self._it)

        def close(self):
            pass

    # Object moves along x: 15 -> 25 (in trap [20..40]) -> 50 (exits trap) -> 75 (crosses line x=70)
    x_positions = [(5, 25), (20, 40), (45, 65), (70, 90)]

    class ScriptedDetector:
        def __init__(self):
            self._idx = 0

        def detect(self, frame: FramePacket) -> Detections:
            x1, x2 = x_positions[self._idx]
            self._idx += 1
            return Detections(
                frame.stamp,
                frame.geometry,
                (Detection(BoundingBox(float(x1), 20.0, float(x2), 40.0), 0.95, "ok"),),
            )

    class MemorySink:
        def __init__(self):
            self.events = []
            self.correlations = []

        def write(self, events, correlations):
            self.events.extend(events)
            self.correlations.extend(correlations)

    sink = MemorySink()
    pipe = Pipeline(
        run_id="run-1",
        source=SequenceSource(),
        preprocessor=RoiCropPreprocessor(0, 0, 100, 100),
        detector=ScriptedDetector(),
        tracker=IoUTracker(iou_threshold=0.05),
        trap_observer=ZoneTrapObserver(
            x_min=20.0, y_min=10.0, x_max=40.0, y_max=50.0, unresolved_timeout_frames=2
        ),
        passage_observer=LinePassageObserver(axis="x", position=70.0, direction="forward"),
        correlator=TrackEventCorrelator(),
        sensor=VirtualSensor("run-1"),
        sink=sink,
    )
    summary = pipe.run()
    assert summary.frames == 4
    assert summary.counts.ok == 1
    assert summary.counts.total == 1
    assert len(sink.events) == 2
    assert len(sink.correlations) == 1
    trap_events = [e for e in sink.events if hasattr(e, "outcome")]
    assert trap_events[0].outcome is TrapOutcome.PASSED


def test_trap_disappearance_is_unresolved_never_rejected():
    geom = FrameGeometry(100, 100, PixelFormat.BGR8)
    trap = ZoneTrapObserver(
        x_min=20.0, y_min=10.0, x_max=40.0, y_max=50.0, unresolved_timeout_frames=2
    )
    tracker = IoUTracker(max_missed_frames=0)

    # Frame 0: observed inside trap
    s0 = tracker.update(
        Detections(make_stamp(0), geom, (Detection(BoundingBox(22, 20, 38, 40), 0.9, "ng"),))
    )
    assert trap.observe(s0) == ()

    # Frame 1 & 2: disappears inside trap
    s1 = tracker.update(Detections(make_stamp(1), geom, ()))
    assert trap.observe(s1) == ()
    s2 = tracker.update(Detections(make_stamp(2), geom, ()))
    events = trap.observe(s2)
    assert len(events) == 1
    assert events[0].outcome is TrapOutcome.UNRESOLVED


def test_video_file_source_and_v2_config(tmp_path):
    cfg_path = Path(__file__).resolve().parents[1] / "configs/video_pipeline.yaml"
    cfg = load_config(cfg_path)
    assert cfg.source.kind == "video"
    assert cfg.sensing.passage is not None
    assert cfg.sensing.passage.position == 450.0
    assert cfg.sensing.trap is not None
    assert (
        cfg.sensing.trap.x_min,
        cfg.sensing.trap.y_min,
        cfg.sensing.trap.x_max,
        cfg.sensing.trap.y_max,
    ) == (100.0, 120.0, 260.0, 240.0)

    import cv2
    import numpy as np

    video_path = tmp_path / "test.avi"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (16, 12))
    for i in range(3):
        frame = np.full((12, 16, 3), i * 40, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    src = VideoFileSource("run-v", "sess-v", video_path, max_frames=2)
    src.open()
    r0 = src.read()
    r1 = src.read()
    r2 = src.read()
    src.close()
    assert r0.status is ReadStatus.FRAME
    assert r1.status is ReadStatus.FRAME
    assert r2.status is ReadStatus.END
    assert r0.packet.geometry.width == 16
    assert r0.packet.geometry.height == 12
    assert r0.packet.stamp.timestamp_basis is TimestampBasis.VIDEO_PTS
