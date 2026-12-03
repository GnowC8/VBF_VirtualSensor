"""Controlled offline fixture checks; not validation on real feeder data."""

import logging

import cv2
import numpy as np
from fastapi.testclient import TestClient

from bowlfeeder.application.runtime import load_config
from bowlfeeder.main import compose
from bowlfeeder.ui.server import create_app


def test_upload_label_and_count_through_single_pipeline(tmp_path):
    rng = np.random.default_rng(4)
    exemplar = rng.integers(20, 240, (20, 20, 3), dtype=np.uint8)
    video = tmp_path / "fixture.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 20, (200, 120))
    assert writer.isOpened()
    for i in range(40):
        image = np.zeros((120, 200, 3), np.uint8)
        x = 20 + 3 * i
        image[40:60, x : x + 20] = exemplar
        writer.write(image)
    writer.release()
    app = create_app(pipeline_factory=compose, repo_root=tmp_path / "repo")
    with TestClient(app) as client:
        assert client.post("/api/offline/upload?name=fixture.avi", content=b"x").status_code == 409
        storage = {"root": str(tmp_path / "datasets"), "dataset": "working", "confirmed": True}
        assert client.post("/api/offline/storage", json=storage).status_code == 200
        assert not (tmp_path / "datasets").exists()
        response = client.post("/api/offline/upload?name=fixture.avi", content=video.read_bytes())
        assert response.status_code == 200
        media = response.json()["media_id"]
        frame = client.get(f"/api/offline/{media}/frame").json()
        assert (frame["width"], frame["height"]) == (200, 120)
        payload = {
            "annotations": [{"label": "phoi", "box": [20, 40, 40, 60]}],
            "position": 100,
            "threshold": 0.75,
            "max_frames": 40,
            "prepare_approved": True,
        }
        response = client.post(f"/api/offline/{media}/prepare", json=payload)
        assert response.status_code == 200, response.text
        directory = response.json()["directory"]
        from pathlib import Path

        cfg = load_config(Path(directory) / "config.yaml")
        result = compose(cfg, "fixture-run", logging.getLogger("test")).run()
        assert result.frames == 40
        assert result.counts.total == 1
        payload["annotations"][0]["box"] = [-1, 40, 40, 60]
        assert client.post(f"/api/offline/{media}/prepare", json=payload).status_code == 422
        assert client.post("/api/offline/upload?name=bad.exe", content=b"x").status_code == 422
        extracted = client.post(
            f"/api/offline/{media}/extract",
            json={"start": 2, "every": 4, "count": 3, "create_zip": True},
        )
        assert extracted.status_code == 200, extracted.text
        data = extracted.json()
        assert [f["sequence"] for f in data["frames"]] == [2, 6, 10]
        import io
        import json
        import zipfile

        bundle = zipfile.ZipFile(io.BytesIO(client.get(data["download"]).content))
        assert len(bundle.namelist()) == 4
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["frames"][1]["source_time_s"] > 0
        selected_id = data["frames"][1]["media_id"]
        selected = client.get(f"/api/offline/{selected_id}/frame").json()
        assert selected["origin"]["sequence"] == 6
        saved = client.post(
            f"/api/offline/{selected_id}/labels",
            json={"position": 0, "annotations": [{"label": "phoi", "box": [38, 40, 58, 60]}]},
        )
        assert saved.status_code == 200
        annotation_zip = zipfile.ZipFile(io.BytesIO(client.get(saved.json()["download"]).content))
        assert json.loads(annotation_zip.read("annotations.json"))["origin"]["sequence"] == 6
        ok, png = cv2.imencode(".png", exemplar)
        assert ok
        uploaded_image = client.post("/api/offline/upload?name=my_part.png", content=png.tobytes())
        assert uploaded_image.status_code == 200
        assert uploaded_image.json()["kind"] == "image"
        image_id = uploaded_image.json()["media_id"]
        assert client.get(f"/api/offline/{image_id}/frame").json()["width"] == 20
        assert client.get(f"/api/offline/{image_id}/image").content == png.tobytes()
        assert client.post(f"/api/offline/{image_id}/extract", json={}).status_code == 422
        assert (
            client.post("/api/offline/upload?name=bad.png", content=b"invalid").status_code == 422
        )
    restarted = create_app(pipeline_factory=compose, repo_root=tmp_path / "repo")
    with TestClient(restarted) as client:
        assert client.post("/api/offline/storage", json=storage).status_code == 200
        assert client.get("/api/offline/datasets").json()["datasets"][0]["images"] == 4
        reopened = client.get("/api/offline/dataset").json()["images"]
        assert len(reopened) == 4
        assert any(asset["annotations"] for asset in reopened)
