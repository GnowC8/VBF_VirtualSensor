import time
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from bowlfeeder.main import compose, create_workbench
from bowlfeeder.ui.server import create_app


def fixture_video(tmp_path):
    path = tmp_path / "fixture.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    assert writer.isOpened()
    for index in range(20):
        writer.write(np.full((48, 64, 3), index * 10, np.uint8))
    writer.release()
    return path


def test_video_seek_play_source_lifecycle(tmp_path):
    service = create_workbench()
    try:
        service.open_video(fixture_video(tmp_path))
        service.worker.join(2)
        assert service.state()["frame"]["id"] == 0
        assert service.metadata["total_frames"] == 20
        service.seek(8)
        service.worker.join(2)
        assert service.state()["frame"]["id"] == 8
        service.start()
        time.sleep(0.25)
        service.stop()
        assert service.state()["frame"]["id"] > 8
        assert len(service.frames) <= 2
    finally:
        service.shutdown()


def test_shell_and_offline_api(tmp_path):
    root = Path(__file__).resolve().parents[1]
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=create_workbench, repo_root=root)
    ) as client:
        assert "workbench.js" in client.get("/").text
        assert client.get("/api/workbench/config").json()["version"] == "0.1.0"
        response = client.post("/api/workbench/action", json={"action": "mode", "mode": "online"})
        assert response.status_code == 422
        path = fixture_video(tmp_path)
        response = client.post("/api/workbench/action", json={"action": "open", "path": str(path)})
        assert response.status_code == 200
        time.sleep(0.1)
        assert client.get("/api/workbench/snapshot").content.startswith(b"\x89PNG")
        assert client.get("/legacy").status_code == 200


def test_new_extraction_validation():
    import pytest

    from bowlfeeder.ui.offline import Extraction

    with pytest.raises(ValueError):
        Extraction(method="seconds", interval_s=0)
    assert Extraction(image_format="png").image_format == "png"


def test_extract_seconds_png_and_manifest(tmp_path):
    root = Path(__file__).resolve().parents[1]
    path = fixture_video(tmp_path)
    with TestClient(create_app(pipeline_factory=compose, repo_root=root)) as client:
        result = client.post(
            "/api/offline/storage",
            json={"root": str(tmp_path), "dataset": "extraction", "confirmed": True},
        )
        assert result.status_code == 200
        media = client.post("/api/offline/media", json={"path": str(path)}).json()
        result = client.post(
            f"/api/offline/{media['media_id']}/extract",
            json={
                "method": "seconds",
                "interval_s": 0.5,
                "start_s": 0,
                "end_s": 1.5,
                "count": 3,
                "image_format": "png",
            },
        )
        assert result.status_code == 200, result.text
        data = result.json()
        assert len(data["frames"]) == 3
        assert all(item["file"].endswith(".png") for item in data["frames"])
        assert Path(data["manifest"]).is_file()
        assert data["frames"][1]["source_time_s"] >= 0.5
        assert data["frames"][0]["file"] == "img_fixture_f1.png"
        assert data["frames"][1]["file"] == "img_fixture_f6.png"
        assert data["frames"][1]["frame_number"] == 6
        entry = data["frames"][0]
        assert (entry["width"], entry["height"], entry["pixel_format"]) == (64, 48, "bgr8")
        image = cv2.imdecode(np.frombuffer(client.get(entry["url"]).content, np.uint8), 1)
        assert image.shape == (48, 64, 3)
        assert client.get(data["frames"][0]["url"]).content.startswith(b"\x89PNG")


def test_snapshot_save_requires_approval_and_preserves_frozen_bytes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    service = create_workbench()
    service.open_video(fixture_video(tmp_path))
    service.worker.join(2)
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=lambda: service, repo_root=root)
    ) as client:
        shot = client.post("/api/workbench/snapshots").json()
        import re

        assert re.fullmatch(r"img_\d{8}_\d{6}\.png", shot["filename"])
        captured = client.get(shot["url"]).content
        assert captured.startswith(b"\x89PNG")
        target = tmp_path / "saved" / "snapshot.png"
        payload = {"id": shot["id"], "path": str(target)}
        assert client.post("/api/workbench/snapshots/save", json=payload).status_code == 409
        assert not target.parent.exists()
        service.seek(10)
        service.worker.join(2)
        payload.update(confirmed=True, create_directory=True)
        assert client.post("/api/workbench/snapshots/save", json=payload).status_code == 200
        assert target.read_bytes() == captured
        assert client.post("/api/workbench/snapshots/save", json=payload).status_code == 409
        payload["path"] = str(tmp_path / "invalid.jpg")
        assert client.post("/api/workbench/snapshots/save", json=payload).status_code == 422


def test_sdk_rotation_validation_does_not_write_on_invalid_input():
    from types import SimpleNamespace

    import pytest

    from bowlfeeder.acquisition.mindvision import MindVisionSource

    source = MindVisionSource(SimpleNamespace())
    source.settings = lambda: {"rotation": {"supported": True, "min": 0, "max": 3}}
    with pytest.raises(ValueError, match="Out of range"):
        source.apply_settings({"rotation": 4})


def test_persistent_shell_while_backend_unavailable():
    from bowlfeeder.ui.server import development_gateway

    root = Path(__file__).resolve().parents[1]
    status = {"ready": False, "message": "Backend restarting", "generation": 1}
    with TestClient(development_gateway(root, "http://127.0.0.1:1", status)) as client:
        assert client.get("/").status_code == 200
        assert client.get("/static/workbench.js").status_code == 200
        assert client.get("/api/workbench/config").json()["menus"]
        assert client.get("/api/workbench/state").status_code == 503
        with client.websocket_connect("/ws/dev-reload") as ws:
            assert ws.receive_json()["type"] == "hello"
            message = ws.receive_json()
            assert message["type"] == "backend"
            assert message["ready"] is False


def test_native_video_selection_returns_original_without_copy(monkeypatch):
    import subprocess
    from types import SimpleNamespace

    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout="D:/existing/original.avi")

    monkeypatch.setattr(subprocess, "run", run)
    root = Path(__file__).resolve().parents[1]
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=create_workbench, repo_root=root)
    ) as client:
        response = client.post("/api/workbench/video/choose", json={"kind": "video"})
        assert response.json() == {"path": "D:/existing/original.avi"}
        assert calls[0][-1] == "video"
        assert "askopenfilename" in calls[0][3]
        assert client.get("/api/workbench/state").json()["frame"] is None


def test_interrupted_upload_removes_partial_copy(tmp_path):
    import asyncio

    import pytest

    root = Path(__file__).resolve().parents[1]
    app = create_app(pipeline_factory=compose, repo_root=root)
    with TestClient(app) as client:
        client.post(
            "/api/offline/storage",
            json={"root": str(tmp_path), "dataset": "cancelled", "confirmed": True},
        ).raise_for_status()
        endpoint = next(r.endpoint for r in app.routes if r.path == "/api/offline/upload")

        class InterruptedRequest:
            query_params = {"name": "partial.avi"}

            async def stream(self):
                yield b"incomplete video"
                assert list(tmp_path.rglob("*.avi"))
                raise RuntimeError("transfer cancelled")

        with pytest.raises(RuntimeError, match="transfer cancelled"):
            asyncio.run(endpoint(InterruptedRequest()))
        assert not list(tmp_path.rglob("*.avi"))


def test_record_start_name_and_fps_are_generated_by_backend(monkeypatch):
    from datetime import datetime

    import bowlfeeder.ui.workbench as api

    class Clock:
        @classmethod
        def now(cls, tz):
            assert tz.utcoffset(None).total_seconds() == 7 * 3600
            return datetime(2026, 12, 3, 15, 9, 16, tzinfo=tz)

    monkeypatch.setattr(api, "datetime", Clock)
    service = create_workbench()
    monkeypatch.setattr(service, "state", lambda: {"acquisition_fps": 29.75})
    monkeypatch.setattr(
        service, "start_recording", lambda path, fps: {"path": str(path), "nominal_fps": fps}
    )
    root = Path(__file__).resolve().parents[1]
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=lambda: service, repo_root=root)
    ) as client:
        path = str(root / "data/working/videos/old_dialog_time.avi")
        response = client.post(
            "/api/workbench/record",
            json={"path": path, "confirmed": True, "auto_name": True, "fps": 1},
        )
        assert Path(response.json()["path"]).name == "vid_03122026_150916.avi"
        assert response.json()["nominal_fps"] == 29.75


def scheduled_service(factory):
    from bowlfeeder.application.acquisition_service import AcquisitionService
    from bowlfeeder.core.models import (
        FrameGeometry,
        FramePacket,
        FrameStamp,
        PixelFormat,
        TimestampBasis,
    )

    service = AcquisitionService(None, None, None, None, factory)
    service.mode, service.acquisition = "online", "RUNNING"
    service.started, service.acquired = time.monotonic() - 1, 30
    frame = FramePacket(
        FrameStamp(
            "test", "session", "camera", 0, 0, TimestampBasis.HOST_MONOTONIC, time.monotonic_ns()
        ),
        FrameGeometry(64, 48, PixelFormat.BGR8),
        bytes(64 * 48 * 3),
    )
    service.frames.append(frame)
    return service, frame


def wait_schedule(service, phase):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if service.schedule_state()["phase"] == phase:
            return
        time.sleep(0.005)
    raise AssertionError(service.schedule_state())


def test_auto_record_countdown_duration_and_finalize(tmp_path):
    import json

    from bowlfeeder.acquisition.video_source import VideoRecorder

    service, frame = scheduled_service(VideoRecorder)
    names = []

    def path_at_start():
        names.append(time.monotonic())
        return tmp_path / "vid_03122026_120000.avi"

    armed = time.monotonic()
    service.schedule_recording(path_at_start, 0.1, 0.2)
    assert not list(tmp_path.iterdir())
    wait_schedule(service, "recording")
    assert names[0] - armed >= 0.09
    for _ in range(8):
        service.on_step(frame)
        time.sleep(0.015)
    wait_schedule(service, "completed")
    service.stop_recording()
    assert service.acquisition == "RUNNING"
    manifest = json.loads(next(tmp_path.glob("*.manifest.json")).read_text())
    stamps = next(tmp_path.glob("*.timestamps.jsonl")).read_text().splitlines()
    cap = cv2.VideoCapture(str(next(tmp_path.glob("*.avi"))))
    try:
        count = 0
        while cap.read()[0]:
            count += 1
    finally:
        cap.release()
    assert count == manifest["written"] == len(stamps) > 0
    assert manifest["requested_duration_s"] == 0.2
    assert manifest["dropped"] == 0


def test_auto_record_cancel_and_stop_live_prevent_delayed_start():
    calls = []
    service, _ = scheduled_service(lambda *args: calls.append(args))
    service.schedule_recording(lambda: "never-created.avi", 0.1, 1)
    service.stop_recording()
    time.sleep(0.15)
    assert not calls and service.schedule_state()["phase"] == "cancelled"
    service.schedule_recording(lambda: "never-created.avi", 0.1, 1)
    service.stop()
    time.sleep(0.15)
    assert not calls and service.acquisition == "IDLE"


def test_auto_record_invalid_times_and_start_failure():
    import pytest

    def broken(*args):
        raise OSError("encoder failed")

    service, _ = scheduled_service(broken)
    for delay, duration in [(float("nan"), 1), (-1, 1), (0, 0), (0, float("inf"))]:
        with pytest.raises(ValueError):
            service.schedule_recording(lambda: "unused.avi", delay, duration)
    service.schedule_recording(lambda: "unused.avi", 0.01, 0.1)
    wait_schedule(service, "error")
    assert "encoder failed" in service.schedule_state()["error"]
    assert service.recorder is None


def review_fixture(tmp_path):
    from bowlfeeder.acquisition.video_source import VideoRecorder

    service, frame = scheduled_service(VideoRecorder)
    service.attach_review_storage(tmp_path / "drafts", create_workbench())
    target = tmp_path / "videos" / "vid_03122026_120000.avi"
    service.start_recording(target, 30)
    for _ in range(5):
        service.on_step(frame)
        time.sleep(0.01)
    service.stop_recording()
    return service, target


def test_recording_preview_then_explicit_save(tmp_path):
    import json

    service, target = review_fixture(tmp_path)
    try:
        clip = service.state()["record_review"]
        assert clip["state"] == "ready"
        assert not target.exists()
        draft = Path(clip["draft_path"])
        assert draft.is_file()
        service.open_review(clip["id"])
        service.review_player.worker.join(2)
        assert service.review_player.state()["frame"]["id"] == 0
        service.review_player.seek(2)
        service.review_player.worker.join(2)
        assert service.review_player.state()["frame"]["id"] == 2
        assert service.acquisition == "RUNNING"
        result = service.finish_review(clip["id"], target)
        assert result["state"] == "saved"
        assert target.is_file() and not draft.exists()
        manifest = json.loads(target.with_suffix(".manifest.json").read_text())
        assert manifest["review_accepted"] is True
        assert manifest["path"] == str(target)
        assert target.with_suffix(".timestamps.jsonl").is_file()
    finally:
        service.shutdown()


def test_review_discard_recovery_and_no_overwrite(tmp_path):
    import pytest

    service, target = review_fixture(tmp_path)
    try:
        from bowlfeeder.acquisition.video_source import VideoRecorder

        recovered, _ = scheduled_service(VideoRecorder)
        recovered.attach_review_storage(tmp_path / "drafts", create_workbench())
        assert recovered.review["id"] == service.review["id"]
        target.parent.mkdir()
        marker = target.with_suffix(".manifest.json")
        marker.write_text("preserve existing metadata")
        with pytest.raises(FileExistsError):
            recovered.finish_review(recovered.review["id"], target)
        assert marker.read_text() == "preserve existing metadata"
        assert not target.exists()
        with pytest.raises(RuntimeError):
            recovered.finish_review("not-this-draft")
        draft = Path(recovered.review["draft_path"])
        result = recovered.finish_review(recovered.review["id"])
        assert result["state"] == "discarded"
        assert not draft.parent.exists()
        assert marker.is_file()
        recovered.shutdown()
    finally:
        service.shutdown()


def test_auto_record_waits_for_review_and_save_requires_confirmation(tmp_path):
    from bowlfeeder.acquisition.video_source import VideoRecorder

    service, frame = scheduled_service(VideoRecorder)
    service.attach_review_storage(tmp_path / "drafts", create_workbench())
    target = tmp_path / "videos" / "vid_03122026_120000.avi"
    service.schedule_recording(lambda: target, 0.03, 0.12)
    wait_schedule(service, "recording")
    for _ in range(4):
        service.on_step(frame)
        time.sleep(0.01)
    wait_schedule(service, "completed")
    assert service.review["state"] == "ready" and not target.exists()
    root = Path(__file__).resolve().parents[1]
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=lambda: service, repo_root=root)
    ) as client:
        clip_id = service.review["id"]
        assert (
            client.post(
                "/api/workbench/review", json={"action": "save", "id": clip_id, "path": str(target)}
            ).status_code
            == 409
        )
        assert (
            client.post("/api/workbench/review", json={"action": "open", "id": clip_id}).status_code
            == 200
        )
        assert (
            client.post(
                "/api/workbench/review",
                json={"action": "discard", "id": clip_id, "confirmed": True},
            ).status_code
            == 200
        )
        assert not target.exists()


def test_extract_inspector_is_independent_of_camera_service(tmp_path):
    service = create_workbench()
    service.mode, service.acquisition = "online", "RUNNING"
    root = Path(__file__).resolve().parents[1]
    path = fixture_video(tmp_path)
    with TestClient(
        create_app(pipeline_factory=compose, workbench_factory=lambda: service, repo_root=root)
    ) as client:
        response = client.post("/api/workbench/extract/source", json={"path": str(path)})
        assert response.status_code == 200
        assert response.json()["metadata"]["total_frames"] == 20
        service.extract_player.worker.join(2)
        with client.websocket_connect("/ws/workbench/extract") as socket:
            data = socket.receive_json()
            assert data["state"]["frame"]["id"] == 0
            assert data["image"]
        client.post("/api/workbench/extract/source", json={"action": "seek", "index": 8})
        service.extract_player.worker.join(2)
        assert service.extract_player.state()["frame"]["id"] == 8
        assert service.mode == "online" and service.acquisition == "RUNNING"


def test_extracted_image_names_follow_source_video():
    from bowlfeeder.ui.offline import extraction_frame_name

    assert extraction_frame_name("vid_03122026_155847.avi", 0, "png") == (
        "img_03122026_155847_f1.png"
    )
    assert extraction_frame_name("vid_03122026_155847.avi", 30, "jpg") == (
        "img_03122026_155847_f31.jpg"
    )
    assert extraction_frame_name("external video.mp4", 7, "png") == "img_external_video_f8.png"


def test_extraction_name_collision_preserves_existing_and_rolls_back_new(tmp_path):
    root = Path(__file__).resolve().parents[1]
    video = fixture_video(tmp_path)
    with TestClient(create_app(pipeline_factory=compose, repo_root=root)) as client:
        client.post(
            "/api/offline/storage",
            json={"root": str(tmp_path), "dataset": "names", "confirmed": True},
        ).raise_for_status()
        source = client.post("/api/offline/media", json={"path": str(video)}).json()
        url = f"/api/offline/{source['media_id']}/extract"
        first = client.post(url, json={"start": 5, "every": 5, "count": 1, "image_format": "png"})
        assert first.status_code == 200
        image = tmp_path / "names/images/img_fixture_f6.png"
        original = image.read_bytes()
        conflict = client.post(
            url, json={"start": 0, "every": 5, "count": 2, "image_format": "png"}
        )
        assert conflict.status_code == 422
        assert image.read_bytes() == original
        assert not (image.parent / "img_fixture_f1.png").exists()
        assert len(list((tmp_path / "names/manifests").glob("*.json"))) == 1
        assert not (tmp_path / "names/archives").exists()


def test_image_draft_review_save_optional_zip_and_recovery(tmp_path):
    root = tmp_path / "repo"
    video = fixture_video(tmp_path)
    app = create_app(pipeline_factory=compose, repo_root=root)
    with TestClient(app) as client:
        client.post(
            "/api/offline/storage",
            json={"root": str(tmp_path), "dataset": "reviewed", "confirmed": True},
        ).raise_for_status()
        source = client.post("/api/offline/media", json={"path": str(video)}).json()
        data = client.post(
            f"/api/offline/{source['media_id']}/extract",
            json={"draft": True, "count": 3, "every": 5, "image_format": "png"},
        ).json()
        assert not (tmp_path / "reviewed/images").exists()
        assert data["download"] is None
        assert len(client.get("/api/offline/drafts").json()["drafts"]) == 1
    with TestClient(create_app(pipeline_factory=compose, repo_root=root)) as client:
        restored = client.get("/api/offline/drafts").json()["drafts"][0]
        url = f"/api/offline/drafts/{restored['draft_id']}"
        files = [restored["frames"][0]["file"]]
        assert client.post(url + "/save", json={"files": files}).status_code == 409
        saved = client.post(url + "/save", json={"files": files, "confirmed": True}).json()
        assert saved["saved"] == 1 and saved["download"] is None
        assert len(list((tmp_path / "reviewed/images").glob("*.png"))) == 1
        assert not (tmp_path / "reviewed/archives").exists()
        assert not Path(data["directory"]).exists()
        assert client.get(restored["frames"][0]["url"]).status_code == 200
        client.post(
            "/api/offline/storage",
            json={"root": str(tmp_path), "dataset": "zipreview", "confirmed": True},
        )
        source = client.post("/api/offline/media", json={"path": str(video)}).json()
        data = client.post(
            f"/api/offline/{source['media_id']}/extract",
            json={"draft": True, "count": 1, "image_format": "png"},
        ).json()
        url = f"/api/offline/drafts/{data['draft_id']}"
        saved = client.post(
            url + "/save",
            json={"files": [data["frames"][0]["file"]], "confirmed": True, "create_zip": True},
        ).json()
        assert client.get(saved["download"]).status_code == 200
        data = client.post(
            f"/api/offline/{source['media_id']}/extract", json={"draft": True, "count": 1}
        ).json()
        url = f"/api/offline/drafts/{data['draft_id']}"
        assert client.post(url + "/discard", json={"confirmed": True}).status_code == 200
        assert not Path(data["directory"]).exists()
        assert len(list((tmp_path / "reviewed/images").glob("*.png"))) == 1
