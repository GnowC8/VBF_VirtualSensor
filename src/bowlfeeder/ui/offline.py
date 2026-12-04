"""Manual annotation routes; all frame acquisition runs through the injected Pipeline."""

import base64
import json
import logging
import re
import shutil
import threading
import zipfile
from contextlib import nullcontext
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from bowlfeeder.application.runtime import RunConfig, VideoSourceConfig
from bowlfeeder.ui.presenter import (
    decode_still_image,
    encode_frame_jpeg,
    encode_frame_png,
    save_exemplar,
)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_SUFFIXES = {".avi", ".mp4", ".mov", ".mkv"}


def extraction_frame_name(path, sequence, image_format):
    """Human-facing frame number is 1-based; manifests retain 0-based sequence."""
    stem = Path(path).stem
    if stem.lower().startswith("vid_"):
        stem = stem[4:]
    stem = re.sub(r"[^\w.-]+", "_", stem).strip("._") or "video"
    return f"img_{stem}_f{sequence + 1}.{image_format}"


class DraftSelection(BaseModel):
    final_directory: str | None = None
    files: list[str] = Field(default_factory=list, max_length=300)
    confirmed: bool = False
    create_zip: bool = False


class Extraction(BaseModel):
    draft: bool = False
    create_zip: bool = False
    method: Literal["frames", "seconds"] = "frames"
    interval_s: float = Field(default=1, gt=0, le=3600)
    start_s: float = Field(default=0, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    image_format: Literal["jpg", "png"] = "jpg"
    start: int = Field(default=0, ge=0, le=100000)
    every: int = Field(default=30, ge=1, le=10000)
    count: int = Field(default=30, ge=1, le=300)


class MediaPath(BaseModel):
    path: str


class StorageSelection(BaseModel):
    root: str
    dataset: str
    confirmed: bool = False


class Annotation(BaseModel):
    label: str
    box: list[int] = Field(min_length=4, max_length=4)


class Setup(BaseModel):
    sequence: int = Field(default=0, ge=0, le=3000)
    annotations: list[Annotation] = Field(max_length=200)
    axis: str = "x"
    direction: str = "forward"
    position: float = Field(ge=0)
    threshold: float = Field(default=0.7, ge=0.1, le=1)
    max_frames: int = Field(default=300, ge=1, le=100000)
    output_confirmed: bool = False
    prepare_approved: bool = False


def register_offline(app, pipeline_factory, project_root, draft_root=None):
    storage_root = None
    selected_dataset = None
    media = {}
    bundles = {}
    origins = {}
    drafts = {}
    draft_lock = threading.Lock()
    image_draft_root = (
        Path(draft_root) if draft_root else Path(project_root) / "data/working/temp_draft/images"
    )

    def destination():
        if storage_root is None or selected_dataset is None:
            raise HTTPException(409, "Choose and approve dataset storage before creating files")
        return storage_root / selected_dataset

    def storage_payload():
        return {
            "root": str(storage_root) if storage_root else None,
            "dataset": selected_dataset,
            "directory": str(storage_root / selected_dataset)
            if storage_root and selected_dataset
            else None,
        }

    @app.get("/api/offline/storage")
    def get_storage():
        return storage_payload()

    @app.post("/api/offline/storage")
    def set_storage(payload: StorageSelection):
        nonlocal storage_root, selected_dataset
        path = Path(payload.root).expanduser()
        if not payload.confirmed:
            raise HTTPException(409, "Explicit destination approval is required")
        if not path.is_absolute() or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", payload.dataset
        ):
            raise HTTPException(
                422, "Use an absolute root and a name containing letters/digits/_/-"
            )
        root = path.resolve()
        if root.exists() and not root.is_dir():
            raise HTTPException(422, "Storage root is not a folder")
        directory = root / payload.dataset
        if directory.resolve().parent != root:
            raise HTTPException(422, "Dataset folder must remain within selected root")
        storage_root, selected_dataset = root, payload.dataset
        # Selection alone never creates a directory.
        return storage_payload()

    @app.get("/api/offline/datasets")
    def list_datasets():
        if storage_root is None or not storage_root.is_dir():
            return {"datasets": []}
        return {
            "datasets": [
                {"name": p.name, "images": len(list((p / "images").glob("*")))}
                for p in storage_root.iterdir()
                if p.is_dir() and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", p.name)
            ]
        }

    @app.get("/api/offline/dataset")
    def open_dataset():
        directory = destination()
        known_origins = {}
        for path in sorted((directory / "manifests").glob("*.json")):
            try:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                for entry in manifest.get("frames", []):
                    known_origins[entry["file"]] = {
                        "source_video": manifest.get("source_video"),
                        **entry,
                    }
            except (OSError, ValueError, KeyError):
                continue
        result = []
        for path in sorted((directory / "images").glob("*")):
            if path.suffix.lower() not in IMAGE_SUFFIXES or not path.is_file():
                continue
            image_id = uuid4().hex
            media[image_id] = path
            origin = known_origins.get(path.name)
            if origin:
                origins[image_id] = origin
            annotations = []
            candidates = sorted(
                (directory / "annotations").glob(f"{path.stem}_*.json"),
                key=lambda p: p.stat().st_mtime_ns,
            )
            if candidates:
                try:
                    annotations = json.loads(candidates[-1].read_text(encoding="utf-8")).get(
                        "annotations", []
                    )
                except (OSError, ValueError):
                    pass
            result.append(
                {
                    "media_id": image_id,
                    "name": path.name,
                    "kind": "image",
                    "annotations": annotations,
                    "origin": origin,
                }
            )
            if origin and origin.get("source_video"):
                source = Path(origin["source_video"])
                if source.is_file() and source.suffix.lower() in VIDEO_SUFFIXES:
                    source_id = uuid4().hex
                    media[source_id] = source
                    result[-1].update(
                        sequence=origin["sequence"],
                        parentVideo={"media_id": source_id, "name": source.name, "kind": "video"},
                    )
        return {"images": result, **storage_payload()}

    def lookup(media_id):
        if media_id not in media:
            raise HTTPException(404, "Video not registered; select it again")
        return media[media_id]

    def capture(path, sequence):
        if path.suffix.lower() in IMAGE_SUFFIXES:
            if sequence != 0:
                raise ValueError("Still images have frame index 0")
            return decode_still_image(path)

        class Capture:
            frame = None

            def on_step(self, frame, *_):
                self.frame = frame

        observer = Capture()
        cfg = RunConfig(source=VideoSourceConfig(str(path), max_frames=sequence + 1))
        pipeline_factory(
            cfg, str(uuid4()), logging.getLogger("offline-preview"), step_observer=observer
        ).run()
        if observer.frame is None or observer.frame.stamp.sequence != sequence:
            raise ValueError("Requested frame is past the end of this video")
        return observer.frame

    @app.post("/api/offline/media")
    def register(payload: MediaPath):
        path = Path(payload.path).resolve()
        if path.suffix.lower() not in VIDEO_SUFFIXES | IMAGE_SUFFIXES or not path.is_file():
            raise HTTPException(422, "Provide an existing video or image path")
        media_id = uuid4().hex
        media[media_id] = path
        return {
            "media_id": media_id,
            "name": path.name,
            "kind": "image" if path.suffix.lower() in IMAGE_SUFFIXES else "video",
        }

    @app.post("/api/offline/upload")
    async def upload(request: Request):
        suffix = Path(request.query_params.get("name", "video.mp4")).suffix.lower()
        if suffix not in VIDEO_SUFFIXES | IMAGE_SUFFIXES:
            raise HTTPException(422, "Unsupported video/image extension")
        media_id = uuid4().hex
        data_root = destination()
        upload_dir = data_root / ("images" if suffix in IMAGE_SUFFIXES else "videos")
        upload_dir.mkdir(parents=True, exist_ok=True)
        target = upload_dir / (media_id + suffix)
        size = 0
        try:
            with target.open("xb") as dest:
                async for chunk in request.stream():
                    size += len(chunk)
                    if suffix in IMAGE_SUFFIXES and size > 40 * 1024**2:
                        raise HTTPException(413, "Image exceeds 40 MiB")
                    if size > 12 * 1024**3:
                        raise HTTPException(413, "Video exceeds 12 GiB; use its local path")
                    dest.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        if suffix in IMAGE_SUFFIXES:
            try:
                decode_still_image(target)
            except ValueError as exc:
                target.unlink(missing_ok=True)
                raise HTTPException(422, str(exc)) from exc
        media[media_id] = target
        return {
            "media_id": media_id,
            "name": request.query_params.get("name", target.name),
            "path": str(target),
            "kind": "image" if suffix in IMAGE_SUFFIXES else "video",
        }

    @app.post("/api/offline/{media_id}/extract")
    def extract(media_id: str, payload: Extraction):
        path = lookup(media_id)
        if path.suffix.lower() not in VIDEO_SUFFIXES:
            raise HTTPException(422, "Extraction requires a video")
        last = (
            (payload.start + (payload.count - 1) * payload.every)
            if payload.method == "frames"
            else 100000
        )
        if payload.end_s is not None and payload.end_s <= payload.start_s:
            raise HTTPException(422, "End time must be after start time")
        if last > 100000:
            raise HTTPException(422, "Extraction end frame exceeds 100000")
        bundle_id = uuid4().hex
        directory = destination()
        final_directory = directory
        if payload.draft:
            directory = image_draft_root / bundle_id
        images_dir = directory if payload.draft else directory / "images"
        manifests_dir = directory if payload.draft else directory / "manifests"
        archives_dir = directory / "archives"
        for folder in (images_dir, manifests_dir):
            folder.mkdir(parents=True, exist_ok=True)
        entries = []
        created = []

        class Extractor:
            next_time = payload.start_s
            past_end = False

            def should_stop(self):
                return self.past_end or len(entries) >= payload.count

            def wait_if_paused(self):
                pass

            def on_step(self, frame, *_):
                seq = frame.stamp.sequence
                timestamp = frame.stamp.source_time_s
                if len(entries) >= payload.count or timestamp < payload.start_s:
                    return
                if payload.end_s is not None and timestamp > payload.end_s:
                    self.past_end = True
                    return
                if payload.method == "frames":
                    if seq < payload.start or (seq - payload.start) % payload.every:
                        return
                else:
                    if timestamp < self.next_time:
                        return
                    self.next_time = timestamp + payload.interval_s
                name = extraction_frame_name(path, seq, payload.image_format)
                with (images_dir / name).open("xb") as dest:
                    created.append(images_dir / name)
                    dest.write(
                        encode_frame_png(frame)
                        if payload.image_format == "png"
                        else encode_frame_jpeg(frame, quality=95)
                    )
                entries.append(
                    {
                        "sequence": seq,
                        "frame_number": seq + 1,
                        "source_time_s": frame.stamp.source_time_s,
                        "timestamp_method": frame.stamp.timestamp_basis.value,
                        "extraction_method": payload.method,
                        "extraction_interval": payload.every
                        if payload.method == "frames"
                        else payload.interval_s,
                        "file": name,
                        "width": frame.geometry.width,
                        "height": frame.geometry.height,
                        "pixel_format": frame.geometry.pixel_format.value,
                        "image_transforms": frame.geometry.transforms,
                    }
                )

        try:
            cfg = RunConfig(source=VideoSourceConfig(str(path), max_frames=last + 1))
            extractor = Extractor()
            pipeline_factory(
                cfg,
                uuid4().hex,
                logging.getLogger("extract"),
                step_observer=extractor,
                run_control=extractor,
            ).run()
            if not entries:
                raise ValueError("No frames available in selected range")
            archive = archives_dir / f"{bundle_id}.zip"
            manifest = {
                "draft_destination": str(final_directory) if payload.draft else None,
                "source_video": str(path),
                "source_file_bytes": path.stat().st_size,
                "image_geometry": "full source frame; no resize or crop",
                "image_naming": "img_<source stem without vid_>_f<1-based source frame>",
                "sampling": payload.model_dump(),
                "frames": entries,
            }
            manifest_path = manifests_dir / f"{bundle_id}.json"
            with manifest_path.open("x", encoding="utf-8") as output:
                created.append(manifest_path)
                output.write(json.dumps(manifest, indent=2))
            if payload.create_zip and not payload.draft:
                archives_dir.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(archive, "x", zipfile.ZIP_STORED) as z:
                    created.append(archive)
                    z.write(manifest_path, "manifest.json")
                    for entry in entries:
                        z.write(images_dir / entry["file"], entry["file"])
            if payload.draft:
                drafts[bundle_id] = (directory, final_directory, manifest, manifest_path)
            bundles[bundle_id] = images_dir
            bundles[f"archive-{bundle_id}"] = archives_dir
            result = []
            for entry in entries:
                image_id = uuid4().hex
                media[image_id] = images_dir / entry["file"]
                origins[image_id] = {"source_video": str(path), **entry}
                result.append(
                    {
                        **entry,
                        "media_id": image_id,
                        "kind": "image",
                        "name": entry["file"],
                        "url": f"/api/offline/bundles/{bundle_id}/{entry['file']}",
                    }
                )
            return {
                "draft_id": bundle_id if payload.draft else None,
                "final_directory": str(final_directory),
                "frames": result,
                "download": f"/api/offline/bundles/archive-{bundle_id}/{bundle_id}.zip"
                if payload.create_zip and not payload.draft
                else None,
                "directory": str(images_dir),
                "manifest": str(manifest_path),
            }
        except (OSError, ValueError, RuntimeError) as exc:
            for output in reversed(created):
                output.unlink(missing_ok=True)
            detail = (
                "An image with this video/frame name already exists. "
                "Choose another dataset folder; existing images were preserved."
                if isinstance(exc, FileExistsError)
                else str(exc)
            )
            raise HTTPException(422, detail) from exc

    @app.get("/api/offline/drafts")
    def pending_drafts():
        result = []
        with draft_lock:
            for folder in sorted(image_draft_root.glob("*")):
                if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", folder.name):
                    continue
                manifest_path = folder / f"{folder.name}.json"
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    final = Path(manifest["draft_destination"])
                    entries = manifest["frames"]
                    if not final.is_absolute() or any(
                        Path(e["file"]).name != e["file"] or not (folder / e["file"]).is_file()
                        for e in entries
                    ):
                        continue
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                drafts[folder.name] = (folder, final, manifest, manifest_path)
                bundles[folder.name] = folder
                result.append(
                    {
                        "draft_id": folder.name,
                        "directory": str(folder),
                        "final_directory": str(final),
                        "frames": [
                            {**e, "url": f"/api/offline/bundles/{folder.name}/{e['file']}"}
                            for e in entries
                        ],
                    }
                )
        return {"drafts": result}

    def clean_draft(draft_id, draft):
        directory, _, manifest, manifest_path = draft
        for entry in manifest["frames"]:
            (directory / entry["file"]).unlink(missing_ok=True)
        manifest_path.unlink(missing_ok=True)
        directory.rmdir()
        drafts.pop(draft_id, None)

    @app.post("/api/offline/drafts/{draft_id}/save")
    def save_draft(draft_id: str, payload: DraftSelection):
        if not payload.confirmed:
            raise HTTPException(409, "Confirm selected images and destination before Save")
        project_store = getattr(app.state, "annotation_projects", None)
        with draft_lock, project_store.lock if project_store else nullcontext():
            draft = drafts.get(draft_id)
            if draft is None:
                raise HTTPException(404, "Draft not available; extract again")
            directory, final, manifest, _ = draft
            if payload.final_directory is not None:
                final = Path(payload.final_directory)
                if not final.is_absolute():
                    raise HTTPException(422, "Choose an absolute project/output folder")
            if final.name.lower() == "images" and (final.parent / "project.json").is_file():
                raise HTTPException(422, "Choose the project folder, not its images subfolder")
            wanted = set(payload.files)
            entries = [entry for entry in manifest["frames"] if entry["file"] in wanted]
            if not entries or len(entries) != len(wanted):
                raise HTTPException(422, "Select valid draft images")
            created = []
            manifest_path = final / "manifests" / f"{draft_id}.json"
            archive = final / "archives" / f"{draft_id}.zip"
            try:
                (final / "images").mkdir(parents=True, exist_ok=True)
                manifest_path.parent.mkdir(parents=True, exist_ok=True)
                for entry in entries:
                    target = final / "images" / entry["file"]
                    with (
                        target.open("xb") as output,
                        (directory / entry["file"]).open("rb") as source,
                    ):
                        created.append(target)
                        shutil.copyfileobj(source, output)
                saved = {**manifest, "frames": entries, "reviewed": True}
                with manifest_path.open("x", encoding="utf-8") as output:
                    created.append(manifest_path)
                    output.write(json.dumps(saved, indent=2))
                if payload.create_zip:
                    archive.parent.mkdir(parents=True, exist_ok=True)
                    with zipfile.ZipFile(archive, "x", zipfile.ZIP_STORED) as output:
                        created.append(archive)
                        output.write(manifest_path, "manifest.json")
                        for entry in entries:
                            output.write(final / "images" / entry["file"], entry["file"])
                if project_store and final.resolve().parent == project_store.root.resolve():
                    if (final / "project.json").is_file():
                        project_store.reconcile(final.name)
            except (OSError, HTTPException) as exc:
                for target in reversed(created):
                    target.unlink(missing_ok=True)
                raise HTTPException(
                    409, "Save failed; existing files and draft preserved: " + str(exc)
                ) from exc
            bundles[draft_id] = final / "images"
            bundles[f"archive-{draft_id}"] = final / "archives"
            # Retarget media references so review URLs remain valid after Save.
            for key, target in list(media.items()):
                if target.parent == directory and target.name in wanted:
                    media[key] = final / "images" / target.name
            clean_draft(draft_id, draft)
            return {
                "saved": len(entries),
                "directory": str(final / "images"),
                "manifest": str(manifest_path),
                "download": f"/api/offline/bundles/archive-{draft_id}/{draft_id}.zip"
                if payload.create_zip
                else None,
            }

    @app.post("/api/offline/drafts/{draft_id}/discard")
    def discard_draft(draft_id: str, payload: DraftSelection):
        if not payload.confirmed:
            raise HTTPException(409, "Confirm Discard")
        with draft_lock:
            draft = drafts.get(draft_id)
            if draft is None:
                raise HTTPException(404, "Draft not available")
            clean_draft(draft_id, draft)
            bundles.pop(draft_id, None)
        return {"discarded": True}

    @app.get("/api/offline/bundles/{bundle_id}/{filename}")
    def download_frame(bundle_id: str, filename: str):
        directory = bundles.get(bundle_id)
        if directory is None or Path(filename).name != filename:
            raise HTTPException(404, "Unknown frame bundle")
        target = directory / filename
        if not target.is_file() or target.suffix not in (".jpg", ".png", ".zip", ".json"):
            raise HTTPException(404, "Unknown file")
        return FileResponse(target, filename=filename)

    @app.get("/api/offline/{media_id}/frame")
    def frame_preview(media_id: str, sequence: int = 0):
        if not 0 <= sequence <= 3000:
            raise HTTPException(422, "Frame must be between 0 and 3000")
        try:
            frame = capture(lookup(media_id), sequence)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "image_b64": base64.b64encode(encode_frame_jpeg(frame)).decode(),
            "sequence": frame.stamp.sequence,
            "source_time_s": frame.stamp.source_time_s,
            "timestamp_method": frame.stamp.timestamp_basis.value,
            "width": frame.geometry.width,
            "height": frame.geometry.height,
            "origin": origins.get(media_id),
        }

    @app.get("/api/offline/{media_id}/image")
    def download_image(media_id: str):
        path = lookup(media_id)
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            raise HTTPException(422, "Select an extracted frame or uploaded image")
        return FileResponse(path, filename=path.name)

    @app.post("/api/offline/{media_id}/prepare")
    def prepare(media_id: str, payload: Setup):
        if not payload.prepare_approved:
            raise HTTPException(409, "Approve counting config/exemplar file destinations first")
        path = lookup(media_id)
        if path.suffix.lower() in IMAGE_SUFFIXES:
            raise HTTPException(422, "Save labels for this image; counting requires a video run")
        if payload.axis not in ("x", "y") or payload.direction not in ("forward", "backward"):
            raise HTTPException(422, "Invalid axis/direction")
        try:
            frame = capture(path, payload.sequence)
            g = frame.geometry
            boxes = {}
            for ann in payload.annotations:
                x1, y1, x2, y2 = ann.box
                if ann.label not in ("phoi", "track", "trap", "roi"):
                    raise ValueError("Unknown annotation label")
                if not (0 <= x1 < x2 <= g.width and 0 <= y1 < y2 <= g.height):
                    raise ValueError("Annotation outside source frame")
                boxes.setdefault(ann.label, []).append(ann.box)
            if not boxes.get("phoi"):
                raise ValueError("Draw at least one phoi exemplar")
            roi = boxes.get("roi", [[0, 0, g.width, g.height]])[-1]
            rx, ry, ex, ey = roi
            limit = ex - rx if payload.axis == "x" else ey - ry
            origin = rx if payload.axis == "x" else ry
            line = payload.position - origin
            if not 0 < line < limit:
                raise ValueError("Counting line must be inside ROI")
            directory = destination() / "annotations" / f"counting_{uuid4().hex}"
            directory.mkdir(parents=True)
            template = directory / "exemplar.png"
            save_exemplar(frame, boxes["phoi"][0], template)
            sensing = {
                "passage": {"axis": payload.axis, "position": line, "direction": payload.direction}
            }
            if boxes.get("trap"):
                x1, y1, x2, y2 = boxes["trap"][-1]
                if not (rx <= x1 < x2 <= ex and ry <= y1 < y2 <= ey):
                    raise ValueError("Trap must be inside ROI")
                if payload.axis != "x":
                    raise ValueError(
                        "Current trap observer supports x travel only; remove trap for y"
                    )
                sensing["trap"] = dict(
                    zip(("x_min", "y_min", "x_max", "y_max"), (x1 - rx, y1 - ry, x2 - rx, y2 - ry))
                )
                sensing["trap"].update(direction=payload.direction, timeout_frames=5)
            config = {
                "schema_version": 2,
                "source": {
                    "kind": "video",
                    "path": str(path),
                    "max_frames": payload.max_frames,
                    "fallback_fps": 30.0,
                },
                "vision": {
                    "roi": dict(zip(("x_min", "y_min", "x_max", "y_max"), roi)),
                    "detector": {
                        "kind": "template",
                        "model_path": str(template),
                        "conf_threshold": payload.threshold,
                        "iou_threshold": 0.3,
                    },
                    "tracker": {"iou_threshold": 0.15, "max_missed_frames": 5},
                },
                "sensing": sensing,
                "runtime": {"max_consecutive_timeouts": 3},
                "logging": {"level": "WARNING"},
            }
            annotations = payload.model_dump()
            annotations.update(
                video=str(path),
                method="human",
                detector="template-baseline",
                note="Unverified count; no ground truth or neural training",
            )
            (directory / "annotations.json").write_text(
                json.dumps(annotations, indent=2), encoding="utf-8"
            )
            text = json.dumps(config, indent=2)
            (directory / "config.yaml").write_text(text, encoding="utf-8")
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "yaml": text,
            "directory": str(directory),
            "measurement": "output" if payload.output_confirmed else "experimental-passage",
        }

    @app.post("/api/offline/{media_id}/labels")
    def save_labels(media_id: str, payload: Setup):
        path = lookup(media_id)
        try:
            frame = capture(path, payload.sequence)
            for ann in payload.annotations:
                x1, y1, x2, y2 = ann.box
                if ann.label not in ("phoi", "track", "trap", "roi") or not (
                    0 <= x1 < x2 <= frame.geometry.width and 0 <= y1 < y2 <= frame.geometry.height
                ):
                    raise ValueError("Invalid annotation label or coordinates")
            directory = destination()
            annotations_dir = directory / "annotations"
            archives_dir = directory / "archives"
            for folder in (annotations_dir, archives_dir):
                folder.mkdir(parents=True, exist_ok=True)
            version_id = uuid4().hex
            annotation_path = annotations_dir / f"{path.stem}_{version_id}.json"
            document = {
                "video": str(path),
                "sequence": payload.sequence,
                "source_time_s": frame.stamp.source_time_s,
                "timestamp_method": frame.stamp.timestamp_basis.value,
                "method": "human",
                "width": frame.geometry.width,
                "height": frame.geometry.height,
                "annotations": [ann.model_dump() for ann in payload.annotations],
                "origin": origins.get(media_id),
            }
            annotation_path.write_text(json.dumps(document, indent=2), encoding="utf-8")
            archive = archives_dir / f"{version_id}.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
                z.writestr("frame.jpg", encode_frame_jpeg(frame, quality=95))
                z.write(annotation_path, "annotations.json")
            bundles[version_id] = archives_dir
            return {
                "directory": str(annotations_dir),
                "labels": len(payload.annotations),
                "download": f"/api/offline/bundles/{version_id}/{version_id}.zip",
            }
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(422, str(exc)) from exc
