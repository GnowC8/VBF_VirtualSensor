import json
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.application.runtime import RunConfig, SyntheticSourceConfig
from bowlfeeder.core.events import EventCorrelation, EventKey, PassageEvent, TrapEvent, TrapOutcome
from bowlfeeder.core.models import (
    Classification,
    FrameGeometry,
    FramePacket,
    FrameRead,
    FrameStamp,
    PixelFormat,
    ReadStatus,
    TimestampBasis,
)
from bowlfeeder.main import compose
from bowlfeeder.sensing.smoke import (
    DisabledCorrelator,
    DisabledPassageObserver,
    DisabledTrapObserver,
)
from bowlfeeder.sensing.virtual_sensor import VirtualSensor
from bowlfeeder.ui.server import create_app
from bowlfeeder.ui.session import FrameRingBuffer, RunSession, StepRecord
from bowlfeeder.vision.smoke import EmptyDetector, EmptyTracker, IdentityPreprocessor


class _NoOpSink:
    def write(self, events, correlations) -> None:
        pass


def _make_packet(run_id: str, seq: int, width: int = 8, height: int = 8) -> FramePacket:
    geom = FrameGeometry(width, height, PixelFormat.BGR8)
    stamp = FrameStamp(
        run_id=run_id,
        session_id="sess",
        source_id="test-src",
        sequence=seq,
        source_time_s=seq * 0.1,
        timestamp_basis=TimestampBasis.SYNTHETIC,
        acquired_monotonic_ns=seq * 1_000_000,
    )
    return FramePacket(stamp=stamp, geometry=geom, pixels=bytes(geom.byte_count))


def test_ring_buffer_evicts_by_count_and_bytes():
    buf = FrameRingBuffer(max_frames=3, max_bytes=400)
    for seq in range(5):
        pkt = _make_packet("r1", seq, width=8, height=8)  # 192 bytes each
        det = EmptyDetector().detect(pkt)
        step = EmptyTracker().update(det)
        from bowlfeeder.core.models import CountSnapshot

        buf.append(
            StepRecord(
                run_id="r1",
                sequence=seq,
                frame=pkt,
                detections=det,
                step=step,
                events=(),
                correlations=(),
                counts=CountSnapshot("r1", 0, 0, 0),
            )
        )
    # 2 frames * 192 bytes = 384 <= 400; 3 frames = 576 > 400 -> only 2 retained
    stats = buf.stats()
    assert stats["buffered_frames"] == 2
    assert stats["buffered_bytes"] == 384
    assert stats["evicted_frames"] == 3
    assert buf.get(0) is None
    assert buf.get(2) is None
    assert buf.get(3) is not None
    assert buf.get(4) is not None


def test_stop_while_paused_unblocks_and_closes_source():
    class InfiniteSource:
        def __init__(self, run_id: str):
            self.run_id = run_id
            self.seq = 0
            self.closed = False

        def open(self) -> None:
            pass

        def read(self) -> FrameRead:
            pkt = _make_packet(self.run_id, self.seq)
            self.seq += 1
            time.sleep(0.01)
            return FrameRead(ReadStatus.FRAME, pkt)

        def close(self) -> None:
            self.closed = True

    sources = []

    def factory(cfg, run_id, logger, step_obs, run_ctrl):
        src = InfiniteSource(run_id)
        sources.append(src)
        return Pipeline(
            run_id=run_id,
            source=src,
            preprocessor=IdentityPreprocessor(),
            detector=EmptyDetector(),
            tracker=EmptyTracker(),
            trap_observer=DisabledTrapObserver(),
            passage_observer=DisabledPassageObserver(),
            correlator=DisabledCorrelator(),
            sensor=VirtualSensor(run_id),
            sink=_NoOpSink(),
            step_observer=step_obs,
            run_control=run_ctrl,
        )

    cfg = RunConfig(source=SyntheticSourceConfig(8, 8, PixelFormat.BGR8, 100, 30.0))
    session = RunSession(
        run_id="run-stop-pause", config=cfg, config_yaml="", pipeline_factory=factory
    )
    session.start()
    while session.frames_processed < 2:
        time.sleep(0.01)
    assert session.pause() == "paused"
    time.sleep(0.03)
    session.stop()
    assert session.wait_finished(timeout=2.0)
    assert session.status == "stopped"
    assert sources[0].closed


def test_step_advances_exactly_one_frame_even_across_timeouts():
    class TimeoutThenFrameSource:
        def __init__(self, run_id: str):
            self.run_id = run_id
            self.reads = iter(
                [
                    FrameRead(ReadStatus.FRAME, _make_packet(run_id, 0)),
                    FrameRead(ReadStatus.TIMEOUT),
                    FrameRead(ReadStatus.TIMEOUT),
                    FrameRead(ReadStatus.FRAME, _make_packet(run_id, 1)),
                    FrameRead(ReadStatus.FRAME, _make_packet(run_id, 2)),
                    FrameRead(ReadStatus.END),
                ]
            )
            self.closed = False

        def open(self) -> None:
            pass

        def read(self) -> FrameRead:
            return next(self.reads)

        def close(self) -> None:
            self.closed = True

    def factory(cfg, run_id, logger, step_obs, run_ctrl):
        return Pipeline(
            run_id=run_id,
            source=TimeoutThenFrameSource(run_id),
            preprocessor=IdentityPreprocessor(),
            detector=EmptyDetector(),
            tracker=EmptyTracker(),
            trap_observer=DisabledTrapObserver(),
            passage_observer=DisabledPassageObserver(),
            correlator=DisabledCorrelator(),
            sensor=VirtualSensor(run_id),
            sink=_NoOpSink(),
            max_consecutive_timeouts=5,
            step_observer=step_obs,
            run_control=run_ctrl,
        )

    cfg = RunConfig(source=SyntheticSourceConfig(8, 8, PixelFormat.BGR8, 3, 30.0))
    session = RunSession(run_id="run-step", config=cfg, config_yaml="", pipeline_factory=factory)
    session.pause()
    session.start()
    time.sleep(0.05)
    assert session.frames_processed == 0

    session.step_once()
    deadline = time.time() + 2.0
    while session.frames_processed < 1 and time.time() < deadline:
        time.sleep(0.01)
    assert session.frames_processed == 1

    session.step_once()
    deadline = time.time() + 2.0
    while session.frames_processed < 2 and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.03)
    assert session.frames_processed == 2  # Must still be paused before frame 2!

    session.stop()
    assert session.wait_finished(timeout=2.0)


def test_events_retained_without_browser_and_failed_run_saves_partial_provenance(tmp_path):
    class FailingSource:
        def __init__(self, run_id: str):
            self.run_id = run_id
            self.idx = 0

        def open(self) -> None:
            pass

        def read(self) -> FrameRead:
            if self.idx >= 2:
                raise RuntimeError("simulated device fault")
            pkt = _make_packet(self.run_id, self.idx)
            self.idx += 1
            return FrameRead(ReadStatus.FRAME, pkt)

        def close(self) -> None:
            pass

    class EmitOnePassageAndTrap:
        def __init__(self, kind: str):
            self.kind = kind
            self.done = False

        def observe(self, step):
            if self.done or step.stamp.sequence != 1:
                return ()
            self.done = True
            key = EventKey(step.stamp.run_id, f"{self.kind}-1")
            if self.kind == "passage":
                return (
                    PassageEvent(
                        key=key,
                        stamp=step.stamp,
                        track_id="t1",
                        boundary_id="outlet",
                        direction="forward",
                        classification=Classification.OK,
                        policy_version="p-v1",
                    ),
                )
            return (
                TrapEvent(
                    key=key,
                    stamp=step.stamp,
                    track_id="t1",
                    trap_id="trap-1",
                    outcome=TrapOutcome.PASSED,
                    policy_version="t-v1",
                ),
            )

    class SimpleCorrelator:
        def correlate(self, events):
            p = [e for e in events if isinstance(e, PassageEvent)]
            t = [e for e in events if isinstance(e, TrapEvent)]
            if p and t:
                return (EventCorrelation(p[0].key, t[0].key, "corr-v1"),)
            return ()

    video_stub = tmp_path / "dummy.mp4"
    video_stub.write_bytes(b"original-bytes")
    cfg_yaml = "\n".join(
        [
            "schema_version: 2",
            "source:",
            "  kind: video",
            f"  path: {video_stub.as_posix()}",
            "  max_frames: 10",
            "  fallback_fps: 30.0",
            "runtime: {max_consecutive_timeouts: 3}",
            "logging: {level: INFO}",
        ]
    )

    def factory(cfg, run_id, logger, step_obs, run_ctrl):
        return Pipeline(
            run_id=run_id,
            source=FailingSource(run_id),
            preprocessor=IdentityPreprocessor(),
            detector=EmptyDetector(),
            tracker=EmptyTracker(),
            trap_observer=EmitOnePassageAndTrap("trap"),
            passage_observer=EmitOnePassageAndTrap("passage"),
            correlator=SimpleCorrelator(),
            sensor=VirtualSensor(run_id),
            sink=_NoOpSink(),
            step_observer=step_obs,
            run_control=run_ctrl,
        )

    app = create_app(
        pipeline_factory=factory,
        output_root=tmp_path / "out",
        repo_root=Path(__file__).resolve().parents[1],
    )
    client = TestClient(app)
    resp = client.post("/api/runs", json={"yaml": cfg_yaml})
    assert resp.status_code == 201
    run_id = resp.json()["run_id"]

    # Wait for background run to fail after 2 frames (no WebSocket connected at all!)
    for _ in range(50):
        st = client.get(f"/api/runs/{run_id}").json()
        if st["status"] == "failed":
            break
        time.sleep(0.02)
    assert st["status"] == "failed"
    assert "simulated device fault" in st["error"]
    assert st["frames_processed"] == 2
    assert st["counts"]["ok"] == 1
    assert st["event_count"] == 2
    assert st["correlation_count"] == 1

    # Modify source file before saving to verify provenance drift detection
    video_stub.write_bytes(b"modified-bytes-after-run")
    save_resp = client.post(f"/api/runs/{run_id}/save")
    assert save_resp.status_code == 200
    run_dir = Path(save_resp.json()["run_dir"])
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "failed"
    assert summary["frames"] == 2
    assert summary["counts"]["ok"] == 1
    assert summary["files_modified_since_run_start"]["source_file"] is True
    lines = [
        json.loads(line)
        for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(lines) == 3  # 2 events + 1 correlation


def test_ui_http_websocket_and_static_assets(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    app = create_app(
        pipeline_factory=compose,
        output_root=tmp_path / "out",
        repo_root=repo_root,
    )
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert "Bowl Feeder Virtual Sensor" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok", "dev_reload": False}

    cfg_yaml = (repo_root / "configs" / "synthetic.yaml").read_text(encoding="utf-8")
    assert client.post("/api/configs/validate", json={"yaml": cfg_yaml}).json()["valid"] is True

    start = client.post("/api/runs", json={"yaml": cfg_yaml})
    assert start.status_code == 201
    run_id = start.json()["run_id"]

    with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
        seen_statuses = []
        for _ in range(30):
            msg = ws.receive_json()
            if msg["type"] == "status":
                seen_statuses.append(msg["status"]["status"])
                if msg["status"]["status"] == "completed":
                    break
        assert "completed" in seen_statuses

    latest = client.get(f"/api/runs/{run_id}/frames/latest")
    assert latest.status_code == 200
    assert latest.json()["metadata"]["run_id"] == run_id


def test_wheel_contains_ui_static_assets(tmp_path):
    import subprocess
    import sys

    repo_root = Path(__file__).resolve().parents[1]
    dist_dir = tmp_path / "dist"
    result = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir)],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    wheels = list(dist_dir.glob("bowlfeeder-*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as zf:
        names = set(zf.namelist())
    assert "bowlfeeder/ui/static/index.html" in names
    assert "bowlfeeder/ui/static/app.js" in names
    assert "bowlfeeder/ui/static/styles.css" in names


def test_online_unreachable_camera_cannot_start():
    def discovery():
        return {"devices": [{"index": 0, "reachable": False}]}

    app = create_app(pipeline_factory=compose, camera_discovery=discovery)
    with TestClient(app) as client:
        assert client.get("/api/cameras").json()["devices"][0]["reachable"] is False
        text = json.dumps(
            dict(
                schema_version=2,
                source=dict(kind="mindvision", sdk_path="unused", camera_index=0),
                runtime=dict(max_consecutive_timeouts=5),
                logging=dict(level="INFO"),
            )
        )
        assert client.post("/api/runs", json={"yaml": text}).status_code == 422


def test_development_changes_wait_for_stable_batch():
    from bowlfeeder.ui.server import DevelopmentChanges

    tracker = DevelopmentChanges({"static/app.js": "a"})
    assert tracker.poll({"static/app.js": "partial"}) == []
    complete = {"static/app.js": "b", "static/styles.css": "c"}
    assert tracker.poll(complete) == []
    assert tracker.poll(complete) == ["static/app.js", "static/styles.css"]
    assert tracker.poll(complete) == []
    assert tracker.poll({}) == []
    assert tracker.poll({}) == ["static/app.js", "static/styles.css"]


def test_production_has_no_development_data_endpoint():
    with TestClient(create_app(pipeline_factory=compose)) as client:
        assert client.get("/api/development/data?path=configs/synthetic.yaml").status_code == 404
        assert client.get("/").headers["cache-control"].startswith("no-store")


def test_development_data_path_and_session():
    with TestClient(create_app(pipeline_factory=compose, dev_reload=True)) as client:
        assert (
            client.get("/api/development/data?path=configs/../../pyproject.toml").status_code == 400
        )
        assert client.get("/api/session").json()["run"] is None


def test_shutdown_requests_stop_and_joins():
    from types import SimpleNamespace

    from bowlfeeder.ui.session import RunManager

    calls = []
    manager = RunManager(pipeline_factory=compose, output_root=Path("unused"))
    manager._runs["test"] = SimpleNamespace(
        stop=lambda: calls.append("stop"),
        wait_finished=lambda timeout: calls.append("join") or True,
    )
    manager.shutdown()
    assert calls == ["stop", "join"]
