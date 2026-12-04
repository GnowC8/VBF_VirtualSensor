"""HTTP adapter for the shared research-workbench shell."""

import asyncio
import base64
import hashlib
import json
import math
import os
import re
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from fastapi import HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from bowlfeeder.ui.offline import extraction_frame_name
from bowlfeeder.ui.presenter import encode_frame_jpeg

CLASS_COLORS = (
    "#16a34a",
    "#dc2626",
    "#2563eb",
    "#ea580c",
    "#eab308",
    "#9333ea",
    "#0891b2",
    "#db2777",
)


class AnnotationProjects:
    """Persistent image/label storage, independent of acquisition and counting."""

    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.RLock()

    def directory(self, slug):
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug):
            raise HTTPException(422, "Project ID: 1–64 lowercase letters, digits, _ or -")
        directory = self.root / slug
        if directory.resolve().parent != self.root.resolve() or directory.is_symlink():
            raise HTTPException(422, "Invalid project directory")
        for name in ("project.json", "images", "annotations"):
            if (directory / name).is_symlink():
                raise HTTPException(422, "Project paths must not be symbolic links")
        return directory

    def read(self, slug):
        path = self.directory(slug) / "project.json"
        if not path.is_file():
            raise HTTPException(404, "Project not found")
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def write(path, data, exclusive=False):
        # No hidden temporary/backup files outside the approved project schema.
        with path.open("x" if exclusive else "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)

    def create(self, slug, name):
        with self.lock:
            directory = self.directory(slug)
            if not isinstance(name, str) or not name.strip() or len(name) > 100:
                raise HTTPException(422, "Enter a project name (maximum 100 characters)")
            if directory.exists():
                raise HTTPException(409, "Project folder already exists; choose another ID")
            data = dict(schema_version=1, id=slug, name=name.strip(), classes=[], images=[])
            directory.mkdir(parents=True, exist_ok=False)
            (directory / "images").mkdir()
            (directory / "annotations").mkdir()
            self.write(directory / "project.json", data, True)
            return data

    def add_class(self, slug, name, color=None):
        with self.lock:
            data = self.read(slug)
            if not isinstance(name, str) or not name.strip() or len(name) > 80:
                raise HTTPException(422, "Enter a class name (maximum 80 characters)")
            name = name.strip()
            if color is None:
                color = CLASS_COLORS[len(data["classes"]) % len(CLASS_COLORS)]
            if not isinstance(color, str) or color.lower() not in CLASS_COLORS:
                raise HTTPException(422, "Choose one of the standard class colors")
            if any(c["name"].casefold() == name.casefold() for c in data["classes"]):
                raise HTTPException(409, "Class already exists")
            data["classes"].append(dict(id=len(data["classes"]), name=name, color=color.lower()))
            self.write(self.directory(slug) / "project.json", data)
            return data

    def set_class_color(self, slug, class_id, color):
        with self.lock:
            data = self.read(slug)
            if not isinstance(color, str) or color.lower() not in CLASS_COLORS:
                raise HTTPException(422, "Choose one of the standard class colors")
            item = next((c for c in data["classes"] if c["id"] == class_id), None)
            if item is None:
                raise HTTPException(404, "Class not found")
            item["color"] = color.lower()
            self.write(self.directory(slug) / "project.json", data)
            return data

    def reconcile(self, slug):
        """Register existing shared images without copying or changing saved labels."""
        with self.lock:
            data = self.read(slug)
            directory = self.directory(slug)
            known = {i["filename"].casefold() for i in data["images"]}
            provenance = {}
            for path in sorted((directory / "manifests").glob("*.json")):
                if path.is_symlink():
                    continue
                try:
                    manifest = json.loads(path.read_text(encoding="utf-8"))
                    for entry in manifest.get("frames", []):
                        provenance[entry["file"]] = {
                            "manifest": path.name,
                            "video": manifest.get("source_video"),
                            "frame": entry,
                        }
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            added = []
            for path in sorted((directory / "images").iterdir()):
                if path.name.casefold() in known or path.is_symlink() or not path.is_file():
                    continue
                if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
                    continue
                content = path.read_bytes()
                image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    raise HTTPException(422, f"Cannot register invalid image: {path.name}")
                height, width = image.shape[:2]
                item = dict(
                    id=uuid4().hex,
                    filename=path.name,
                    original_filename=path.name,
                    width=width,
                    height=height,
                    sha256=hashlib.sha256(content).hexdigest(),
                    source="extract" if path.name in provenance else "project_image",
                )
                if path.name in provenance:
                    item["provenance"] = provenance[path.name]
                added.append(item)
                known.add(path.name.casefold())
            if added:
                data["images"].extend(added)
                self.write(directory / "project.json", data)
            return data

    def upload(self, slug, filename, content):
        if (
            not filename
            or len(filename) > 180
            or filename != Path(filename).name
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', filename)
            or filename.endswith((" ", "."))
            or filename.split(".")[0].upper()
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                *[f"COM{i}" for i in range(1, 10)],
                *[f"LPT{i}" for i in range(1, 10)],
            }
        ):
            raise HTTPException(422, "Invalid image filename")
        suffix = Path(filename).suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            raise HTTPException(422, "Supported images: PNG, JPEG, BMP, WebP")
        if not content or len(content) > 32 * 1024 * 1024:
            raise HTTPException(413, "Image must be between 1 byte and 32 MiB")
        image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise HTTPException(422, "Cannot decode image")
        height, width = image.shape[:2]
        if width * height > 40_000_000:
            raise HTTPException(422, "Image exceeds 40 megapixels")
        digest = hashlib.sha256(content).hexdigest()
        with self.lock:
            data = self.reconcile(slug)
            existing = next((i for i in data["images"] if i["sha256"] == digest), None)
            if existing:
                return {**existing, "reused": True}
            path = self.directory(slug) / "images" / filename
            if path.exists() or any(
                i["filename"].casefold() == filename.casefold() for i in data["images"]
            ):
                raise HTTPException(409, "Filename already exists; rename the new image")
            item = dict(
                id=uuid4().hex,
                filename=filename,
                original_filename=filename,
                width=width,
                height=height,
                sha256=digest,
                source="upload",
            )
            with path.open("xb") as stream:
                stream.write(content)
            data["images"].append(item)
            self.write(self.directory(slug) / "project.json", data)
            return item

    def image(self, slug, image_id):
        data = self.read(slug)
        item = next((i for i in data["images"] if i["id"] == image_id), None)
        if item is None:
            raise HTTPException(404, "Image not found")
        path = self.directory(slug) / "images" / item["filename"]
        if (
            path.is_symlink()
            or path.resolve().parent != (self.directory(slug) / "images").resolve()
        ):
            raise HTTPException(422, "Invalid image path")
        return data, item, path

    def labels(self, slug, image_id):
        self.image(slug, image_id)
        path = self.directory(slug) / "annotations" / f"{image_id}.json"
        if path.is_symlink():
            raise HTTPException(422, "Invalid annotation path")
        result = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.is_file()
            else dict(image_id=image_id, revision=0, status="unlabelled", boxes=[])
        )
        if result["status"] == "negative":
            result["status"] = "reviewed"
        return result

    def save(self, slug, image_id, payload):
        with self.lock:
            data, item, _ = self.image(slug, image_id)
            current = self.labels(slug, image_id)
            if payload.get("revision") != current["revision"]:
                raise HTTPException(
                    409, "Labels changed elsewhere. Reopen this image before saving"
                )
            boxes, status = payload.get("boxes"), payload.get("status")
            if (
                status not in ("draft", "reviewed", "negative")
                or not isinstance(boxes, list)
                or len(boxes) > 500
            ):
                raise HTTPException(422, "Invalid annotation status or boxes")
            classes = {c["id"] for c in data["classes"]}
            for box in boxes:
                if (
                    not isinstance(box, dict)
                    or type(box.get("class_id")) is not int
                    or box["class_id"] not in classes
                ):
                    raise HTTPException(422, "Unknown class ID")
                values = [box.get(k) for k in ("x", "y", "width", "height")]
                if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
                    raise HTTPException(422, "Box coordinates must be finite numbers")
                x, y, width, height = values
                if (
                    x < 0
                    or y < 0
                    or width <= 0
                    or height <= 0
                    or x + width > item["width"]
                    or y + height > item["height"]
                ):
                    raise HTTPException(422, "Box lies outside original image")
            if status == "negative":
                if boxes:
                    raise HTTPException(422, "Legacy negative status requires an empty image")
                status = "reviewed"
            result = dict(
                schema_version=1,
                image_id=image_id,
                revision=current["revision"] + 1,
                status=status,
                coordinate_space="original_image_pixels",
                boxes=boxes,
            )
            self.write(self.directory(slug) / "annotations" / f"{image_id}.json", result)
            return result


def register_annotation(app, root):
    store = AnnotationProjects(root)
    app.state.annotation_projects = store

    def confirmed(payload):
        if payload.get("confirmed") is not True:
            raise HTTPException(409, "Approve the project file destination first")

    @app.get("/api/annotate/projects")
    def projects():
        result = []
        if store.root.is_dir():
            for directory in sorted(store.root.iterdir()):
                if directory.is_dir() and not directory.is_symlink():
                    try:
                        data = store.read(directory.name)
                        result.append(
                            dict(id=data["id"], name=data["name"], count=len(data["images"]))
                        )
                    except (HTTPException, ValueError, OSError, KeyError):
                        continue
        return dict(root=str(store.root), projects=result)

    @app.post("/api/annotate/projects")
    def create_project(payload: dict):
        confirmed(payload)
        return store.create(payload.get("id"), payload.get("name"))

    @app.post("/api/annotate/open")
    def open_project(payload: dict):
        if "id" in payload:
            return store.reconcile(payload["id"])
        value = payload.get("path")
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise HTTPException(422, "Choose an existing project folder")
        directory = Path(value)
        if directory.resolve().parent != store.root.resolve():
            raise HTTPException(422, f"Choose a project inside {store.root}")
        return store.reconcile(directory.name)

    @app.get("/api/annotate/projects/{slug}")
    def project(slug: str):
        with store.lock:
            data = store.reconcile(slug)
            for item in data["images"]:
                labels = store.labels(slug, item["id"])
                item["status"] = labels["status"]
            return data

    @app.post("/api/annotate/projects/{slug}/classes")
    def add_class(slug: str, payload: dict):
        confirmed(payload)
        return store.add_class(slug, payload.get("name"), payload.get("color"))

    @app.post("/api/annotate/projects/{slug}/classes/{class_id}/color")
    def set_class_color(slug: str, class_id: int, payload: dict):
        confirmed(payload)
        return store.set_class_color(slug, class_id, payload.get("color"))

    @app.post("/api/annotate/projects/{slug}/images")
    async def upload_image(slug: str, request: Request, filename: str, confirmed: bool = False):
        if not confirmed:
            raise HTTPException(409, "Approve image destination first")
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > 32 * 1024 * 1024:
                raise HTTPException(413, "Image exceeds 32 MiB")
        return store.upload(slug, filename, bytes(content))

    @app.get("/api/annotate/projects/{slug}/images/{image_id}")
    def image(slug: str, image_id: str):
        return FileResponse(store.image(slug, image_id)[2])

    @app.get("/api/annotate/projects/{slug}/labels/{image_id}")
    def labels(slug: str, image_id: str):
        return store.labels(slug, image_id)

    @app.post("/api/annotate/projects/{slug}/labels/{image_id}")
    def save_labels(slug: str, image_id: str, payload: dict):
        confirmed(payload)
        return store.save(slug, image_id, payload)


def register_workbench(app, service, root):
    register_annotation(app, root / "data/projects")
    static = Path(__file__).parent / "static"

    @app.get("/workbench")
    def shell():
        return FileResponse(static / "workbench.html")

    @app.get("/api/workbench/config")
    def configuration():
        return json.loads((root / "configs/workbench.json").read_text(encoding="utf-8"))

    if service is None:
        return

    @app.get("/api/annotate/assist")
    def assist_status():
        assistant = getattr(service, "annotation_assist", None)
        return assistant.status() if assistant else {"available": False}

    def learning_service():
        learning = getattr(service, "seed_learning", None)
        if learning is None:
            raise HTTPException(503, "Seed learning is not configured")
        return learning

    @app.post("/api/workbench/inference")
    def inference_action(payload: dict):
        try:
            if payload.get("action") == "stop":
                service.stop_inference()
                return service.state()
            if payload.get("algorithm") != "yolo":
                raise ValueError("Choose YOLO detection")
            slug, model_id = payload.get("project"), payload.get("model")
            store = app.state.annotation_projects
            models = learning_service().models(store.directory(slug))
            if model_id not in {m["id"] for m in models}:
                raise ValueError("Choose an available trained model")
            confidence = float(payload.get("confidence", 0.35))
            if not math.isfinite(confidence) or not 0.01 <= confidence <= 0.99:
                raise ValueError("Confidence must be between 0.01 and 0.99")
            if learning_service().running() or service.annotation_assist.lock.locked():
                raise RuntimeError("Another AI job is running; wait before inference")
            path = store.directory(slug) / "training" / model_id / "fit/weights/last.pt"
            service.run_inference(
                dict(
                    project=slug,
                    model=model_id,
                    path=str(path),
                    confidence=confidence,
                    algorithm="yolo",
                )
            )
            return service.state()
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/models")
    def model_registry():
        learning = learning_service()
        entries = []
        for filename, task in (
            ("yolo11n.pt", "Detection initialization"),
            ("sam2.1_t.pt", "Segmentation assistance"),
        ):
            path = root / "models/annotation" / filename
            entries.append(
                dict(
                    name=filename,
                    type="Pretrained",
                    task=task,
                    status="Available" if path.is_file() else "Missing",
                    path=str(path),
                    bytes=path.stat().st_size if path.is_file() else 0,
                )
            )
        store = app.state.annotation_projects
        if store.root.is_dir():
            for project in sorted(store.root.iterdir()):
                if not project.is_dir() or project.is_symlink():
                    continue
                if not (project / "project.json").is_file():
                    continue
                for folder in (project / "training").glob("*"):
                    if not folder.is_dir() or folder.is_symlink():
                        continue
                    manifest = learning.read_json(folder / "manifest.json")
                    if not manifest:
                        continue
                    progress = learning.read_json(folder / "progress.json")
                    path = folder / "fit/weights/last.pt"
                    status = progress.get("status", "unknown")
                    if status == "completed" and not path.is_file():
                        status = "Weights missing/deleted"
                    entries.append(
                        dict(
                            name=folder.name,
                            type="Fine-tuned",
                            project=project.name,
                            status=status,
                            parent=manifest.get("parent_model") or "yolo11n.pt",
                            reviewed_images=len(manifest.get("images", [])),
                            boxes=sum(len(i.get("boxes", [])) for i in manifest.get("images", [])),
                            epochs=manifest.get("epochs"),
                            classes=manifest.get("classes", []),
                            created_at_ns=manifest.get("created_at_ns"),
                            path=str(path),
                            bytes=path.stat().st_size if path.is_file() else 0,
                            evaluation=manifest.get("evaluation"),
                            usage="Available for Annotate and Home offline/online inference",
                        )
                    )
        return {"models": entries}

    def learning_rows(slug):
        store = app.state.annotation_projects
        data = store.read(slug)
        reviewed, unlabelled = [], []
        for item in data["images"]:
            labels = store.labels(slug, item["id"])
            row = {
                **item,
                "path": str(store.image(slug, item["id"])[2]),
                "boxes": labels["boxes"],
                "status": labels["status"],
            }
            if labels["status"] == "reviewed":
                reviewed.append(row)
            else:
                unlabelled.append(row)
        return data, reviewed, unlabelled

    @app.get("/api/annotate/projects/{slug}/learning")
    def learning_state(slug: str):
        store = app.state.annotation_projects
        with store.lock:
            data, reviewed, unlabelled = learning_rows(slug)
        counts = {
            c["id"]: sum(b["class_id"] == c["id"] for i in reviewed for b in i["boxes"])
            for c in data["classes"]
        }
        missing = [c["name"] for c in data["classes"] if counts[c["id"]] == 0]
        warnings = []
        if len(reviewed) < 10:
            warnings.append(
                f"Only {len(reviewed)} Reviewed images: a seed model may overfit. "
                "Review more varied images as you iterate."
            )
        if missing:
            warnings.append("No Reviewed object examples for classes: " + ", ".join(missing))
        status = learning_service().state(store.directory(slug))
        reason = (
            "Save at least one image as Reviewed before Train."
            if not reviewed
            else "Reviewed images have no object boxes. Label an object and Save as Reviewed."
            if not any(i["boxes"] for i in reviewed)
            else "YOLO11n base weights are missing. Check models/annotation/yolo11n.pt."
            if not status["base_ready"]
            else "Another training/Auto Label job is running. Wait or cancel it."
            if status["gpu_busy"]
            else ""
        )
        return {
            **status,
            "can_train": not reason,
            "train_blocked": reason,
            "warnings": warnings,
            "class_examples": counts,
            "reviewed": len(reviewed),
            "reviewed_boxes": sum(len(i["boxes"]) for i in reviewed),
            "unlabelled": sum(row["status"] == "unlabelled" for row in unlabelled),
        }

    @app.post("/api/annotate/projects/{slug}/train")
    def train_seed(slug: str, payload: dict):
        if payload.get("confirmed") is not True:
            raise HTTPException(409, "Approve the dataset snapshot and model run destination")
        store = app.state.annotation_projects
        with store.lock:
            data, reviewed, _ = learning_rows(slug)
            try:
                return learning_service().start_training(
                    store.directory(slug),
                    data["classes"],
                    reviewed,
                    epochs=payload.get("epochs", 20),
                    parent_model=payload.get("parent_model"),
                )
            except (OSError, ValueError, RuntimeError) as exc:
                raise HTTPException(422, str(exc)) from exc

    @app.post("/api/annotate/projects/{slug}/autolabel")
    def autolabel(slug: str, payload: dict):
        if payload.get("confirmed") is not True:
            raise HTTPException(
                409, "Approve saving detector proposals inside the model run folder"
            )
        store = app.state.annotation_projects
        with store.lock:
            _, _, unlabelled = learning_rows(slug)
            image_id = payload.get("image_id")
            if image_id is None:
                unlabelled = [row for row in unlabelled if row["status"] == "unlabelled"]
            if image_id is not None:
                unlabelled = [row for row in unlabelled if row["id"] == image_id]
                if not unlabelled:
                    raise HTTPException(422, "Choose a non-Reviewed image for Auto Label")
        try:
            return learning_service().start_autolabel(
                store.directory(slug),
                payload.get("model_id"),
                unlabelled,
                confidence=float(payload.get("confidence", 0.35)),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(422, str(exc)) from exc

    def image_delete_preview(slug, image_id):
        store = app.state.annotation_projects
        if learning_service().running():
            raise HTTPException(409, "Wait for the active AI job before deleting images")
        _, item, image = store.image(slug, image_id)
        labels = store.labels(slug, image_id)
        annotation = store.directory(slug) / "annotations" / f"{image_id}.json"
        paths = [image] + ([annotation] if annotation.is_file() else [])
        return {
            "paths": [str(p.resolve()) for p in paths],
            "revision": labels["revision"],
            "sha256": item["sha256"],
        }

    @app.get("/api/annotate/projects/{slug}/images/{image_id}/delete-preview")
    def preview_image_delete(slug: str, image_id: str):
        with app.state.annotation_projects.lock:
            return image_delete_preview(slug, image_id)

    @app.post("/api/annotate/projects/{slug}/images/{image_id}/delete")
    def delete_project_image(slug: str, image_id: str, payload: dict):
        store = app.state.annotation_projects
        learning = learning_service()
        if not learning.sam.lock.acquire(blocking=False):
            raise HTTPException(409, "AI is busy")
        try:
            with store.lock:
                preview = image_delete_preview(slug, image_id)
                if payload.get("confirmed") is not True or any(
                    payload.get(key) != value for key, value in preview.items()
                ):
                    raise HTTPException(409, "Confirm exact image/label paths before deleting")
                data, _, image = store.image(slug, image_id)
                if hashlib.sha256(image.read_bytes()).hexdigest() != preview["sha256"]:
                    raise HTTPException(409, "Image changed; reopen before deleting")
                for path in preview["paths"]:
                    Path(path).unlink()
                data["images"] = [i for i in data["images"] if i["id"] != image_id]
                store.write(store.directory(slug) / "project.json", data)
                return {"deleted": preview["paths"]}
        finally:
            learning.sam.lock.release()

    def model_weight_paths(slug, model_id):
        store = app.state.annotation_projects
        learning = learning_service()
        if learning.running():
            raise HTTPException(409, "Wait for the active AI job before deleting model weights")
        if model_id not in {m["id"] for m in learning.models(store.directory(slug))}:
            raise HTTPException(404, "Completed project model not found")
        folder = store.directory(slug) / "training" / model_id / "fit" / "weights"
        for path in (folder, *folder.parents):
            if path.is_symlink():
                raise HTTPException(422, "Model path cannot be a symbolic link")
        return [folder / name for name in ("last.pt", "best.pt") if (folder / name).is_file()]

    @app.get("/api/annotate/projects/{slug}/models/{model_id}/delete-preview")
    def model_delete_preview(slug: str, model_id: str):
        return {"paths": [str(p.resolve()) for p in model_weight_paths(slug, model_id)]}

    @app.post("/api/annotate/projects/{slug}/models/{model_id}/delete")
    def delete_model_weights(slug: str, model_id: str, payload: dict):
        learning = learning_service()
        if not learning.sam.lock.acquire(blocking=False):
            raise HTTPException(409, "AI is busy")
        try:
            paths = model_weight_paths(slug, model_id)
            if payload.get("confirmed") is not True or payload.get("paths") != [
                str(p.resolve()) for p in paths
            ]:
                raise HTTPException(409, "Confirm the exact model weight paths before deletion")
            if any(p.is_symlink() for p in paths):
                raise HTTPException(422, "Model weights cannot be symbolic links")
            for path in paths:
                path.unlink()
            return {"deleted": [str(p) for p in paths]}
        finally:
            learning.sam.lock.release()

    @app.post("/api/annotate/projects/{slug}/learning/cancel")
    def cancel_learning(slug: str):
        learning = learning_service()
        directory = app.state.annotation_projects.directory(slug)
        if learning.task and learning.task["project"] != str(directory.resolve()):
            raise HTTPException(409, "The active job belongs to another project")
        learning.shutdown()
        return learning.state(directory)

    @app.post("/api/annotate/projects/{slug}/suggest/{image_id}")
    def suggest(slug: str, image_id: str, payload: dict):
        if getattr(service, "seed_learning", None) and service.seed_learning.running():
            raise HTTPException(
                409, "GPU is busy with training or Auto Label; wait or cancel that job"
            )
        assistant = getattr(service, "annotation_assist", None)
        if assistant is None:
            raise HTTPException(503, "SAM is not configured")
        _, item, path = app.state.annotation_projects.image(slug, image_id)
        point = payload.get("point")
        if point is not None:
            if (
                not isinstance(point, list)
                or len(point) != 2
                or not all(type(v) in (int, float) and math.isfinite(v) for v in point)
                or not 0 <= point[0] < item["width"]
                or not 0 <= point[1] < item["height"]
            ):
                raise HTTPException(422, "Choose a point inside the original image")
        try:
            return assistant.propose(path, point=point)
        except (RuntimeError, ValueError, OSError) as exc:
            raise HTTPException(422, str(exc)) from exc

    def action(call):
        try:
            return call()
        except (ValueError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=422, detail=f"{type(exc).__name__}: {exc}") from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc

    @app.get("/api/workbench/state")
    def state():
        return service.state()

    @app.get("/api/workbench/devices")
    def devices():
        return action(service.discovery)

    @app.post("/api/workbench/action")
    def command(payload: dict):
        name = payload.get("action")
        operations = {
            "connect": lambda: service.connect(payload.get("index")),
            "disconnect": service.disconnect,
            "close": service.close_video,
            "mode": lambda: service.select_mode(payload.get("mode")),
            "open": lambda: service.open_video(payload.get("path")),
            "start": service.start,
            "stop": service.stop,
            "seek": lambda: service.seek(payload.get("index")),
        }
        if name not in operations:
            raise HTTPException(status_code=400, detail="Unknown action")
        action(operations[name])
        return service.state()

    @app.get("/api/workbench/folders")
    def folders(path: str = "D:/"):
        current = Path(path)
        if not current.is_absolute() or not current.is_dir():
            raise HTTPException(status_code=422, detail="Choose an existing absolute folder")
        try:
            children = []
            for child in current.iterdir():
                try:
                    if child.is_dir() and not child.is_symlink():
                        children.append({"name": child.name, "path": str(child)})
                except OSError:
                    continue
            return {
                "path": str(current),
                "parent": str(current.parent),
                "folders": sorted(children, key=lambda c: c["name"].lower()),
            }
        except OSError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/workbench/video/choose")
    @app.post("/api/workbench/folders/choose")
    def choose_native_folder(payload: dict):
        import subprocess
        import sys

        initial = payload.get("path", "D:/")
        if not isinstance(initial, str):
            raise HTTPException(status_code=422, detail="Invalid folder path")
        kind = payload.get("kind", "folder")
        if kind not in ("folder", "video"):
            raise HTTPException(status_code=422, detail="Invalid chooser kind")
        script = """import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.attributes('-topmost', True)
try:
    if sys.argv[2] == 'video':
        path = filedialog.askopenfilename(
            parent=root, title='Open video without copying', initialdir=sys.argv[1],
            filetypes=[('Video files', '*.avi *.mp4 *.mkv *.mov *.wmv *.m4v'),
                       ('All files', '*.*')])
    else:
        path = filedialog.askdirectory(
            parent=root, title='Choose destination folder',
            initialdir=sys.argv[1], mustexist=True)
    print(path, end='')
finally:
    root.destroy()
"""
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 1
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-c", script, initial, kind],
                startupinfo=startup,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                timeout=180,
                check=True,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise HTTPException(
                status_code=422, detail="Windows file/folder chooser unavailable"
            ) from exc
        return {"path": result.stdout.strip() or None}

    @app.post("/api/workbench/record")
    def record(payload: dict):
        if payload.get("action") == "stop":
            return action(service.stop_recording)
        if payload.get("confirmed") is not True:
            raise HTTPException(status_code=409, detail="Approve video and sidecar destinations")
        target = Path(payload.get("path", ""))
        if not target.is_absolute() or target.suffix.lower() != ".avi":
            raise HTTPException(status_code=422, detail="Choose an absolute .avi file path")

        def recording_path():
            if payload.get("auto_name") is True:
                stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%d%m%Y_%H%M%S")
                return target.with_name(f"vid_{stamp}.avi")
            return target

        if payload.get("scheduled") is True:
            return action(
                lambda: service.schedule_recording(
                    recording_path,
                    float(payload.get("delay_s", 5)),
                    float(payload.get("duration_s", 60)),
                )
            )
        measured = service.state().get("acquisition_fps")
        if not measured:
            raise HTTPException(status_code=409, detail="Start Live and wait for capture FPS")
        return action(lambda: service.start_recording(recording_path(), float(measured)))

    @app.get("/api/workbench/extract/videos")
    def extract_project_videos():
        directory = root / "data/working/videos"
        return {
            "videos": [
                dict(name=p.name, path=str(p.resolve()))
                for p in sorted(directory.glob("*"))
                if p.is_file() and p.suffix.lower() in (".avi", ".mp4", ".mkv", ".mov")
            ]
        }

    @app.get("/api/workbench/extract/source")
    def extract_source_state():
        if service.extract_player is None:
            raise HTTPException(status_code=503, detail="Video inspector unavailable")
        state = service.extract_player.state()
        if state["metadata"].get("source_path"):
            state["metadata"] = {
                **state["metadata"],
                "image_name_example": extraction_frame_name(
                    state["metadata"]["source_path"], 0, "png"
                ),
            }
        return state

    @app.post("/api/workbench/extract/source")
    def extract_source(payload: dict):
        player = service.extract_player
        if player is None:
            raise HTTPException(status_code=503, detail="Video inspector unavailable")
        operation = payload.get("action", "open")
        if operation == "open":
            action(lambda: player.open_video(payload.get("path")))
        elif operation == "seek":
            action(lambda: player.seek(payload.get("index")))
        else:
            raise HTTPException(status_code=422, detail="Unknown inspector action")
        return extract_source_state()

    @app.post("/api/workbench/review")
    def review_clip(payload: dict):
        identity = payload.get("id")
        operation = payload.get("action")
        if operation in ("save", "discard"):
            if payload.get("confirmed") is not True:
                raise HTTPException(status_code=409, detail="Approve Save or Discard first")
            if operation == "save":
                path = payload.get("path")
                if not isinstance(path, str) or not path.strip():
                    raise HTTPException(status_code=422, detail="Choose a final AVI destination")
                return action(lambda: service.finish_review(identity, path))
            return action(lambda: service.finish_review(identity))
        if operation == "open":
            action(lambda: service.open_review(identity))
        else:
            action(lambda: service._review_clip(identity))
            player = service.review_player
            if operation == "play":
                last = player.state().get("frame")
                if last and last["id"] >= (player.metadata.get("total_frames") or 1) - 1:
                    action(lambda: player.seek(0))
                    player.worker.join(3)
                action(player.start)
            elif operation == "pause":
                action(player.stop)
            elif operation == "seek":
                action(lambda: player.seek(payload.get("index")))
            elif operation == "close":
                action(player.close_video)
            else:
                raise HTTPException(status_code=422, detail="Unknown review action")
        return service.review_player.state()

    @app.get("/api/workbench/settings")
    def settings():
        return action(service.settings)

    @app.post("/api/workbench/settings")
    def apply(payload: dict):
        return action(lambda: service.settings(payload))

    captures = OrderedDict()

    def encode_snapshot():
        available = tuple(service.frames)
        if not available:
            raise HTTPException(status_code=409, detail="No acquired frame")
        frame = available[-1]
        g = frame.geometry
        image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise HTTPException(status_code=500, detail="Snapshot encoding failed")
        return encoded.tobytes(), frame

    @app.post("/api/workbench/snapshots")
    def capture_snapshot():
        content, frame = encode_snapshot()
        identity = uuid4().hex
        captures[identity] = content
        while len(captures) > 4:
            captures.popitem(last=False)
        stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%d%m%Y_%H%M%S")
        filename = f"img_{stamp}.png"
        return {
            "id": identity,
            "filename": filename,
            "url": f"/api/workbench/snapshots/{identity}",
            "width": frame.geometry.width,
            "height": frame.geometry.height,
            "frame_id": frame.stamp.sequence,
        }

    @app.get("/api/workbench/snapshots/{identity}")
    def captured_snapshot(identity: str):
        content = captures.get(identity)
        if content is None:
            raise HTTPException(status_code=404, detail="Snapshot expired; capture again")
        return Response(content, media_type="image/png")

    @app.post("/api/workbench/snapshots/save")
    def save_snapshot(payload: dict):
        if payload.get("confirmed") is not True:
            raise HTTPException(status_code=409, detail="Approve the exact save path first")
        identity, value = payload.get("id"), payload.get("path")
        content = captures.get(identity)
        if content is None:
            raise HTTPException(status_code=404, detail="Snapshot expired; capture again")
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status_code=422, detail="Provide an absolute PNG file path")
        target = Path(value)
        if not target.is_absolute() or target.suffix.lower() != ".png":
            raise HTTPException(status_code=422, detail="Use an absolute .png file path")
        try:
            if not target.parent.is_dir():
                if payload.get("create_directory") is not True:
                    raise ValueError("Approve creating the destination directory first")
                target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(content)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail="File exists; choose a new name") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"path": str(target.resolve()), "bytes": len(content)}

    @app.get("/api/workbench/snapshot")
    def snapshot():
        available = tuple(service.frames)
        if not available:
            raise HTTPException(status_code=409, detail="No acquired frame")
        frame = available[-1]
        g = frame.geometry
        image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise HTTPException(status_code=500, detail="Snapshot encoding failed")
        return Response(encoded.tobytes(), media_type="image/png")

    @app.websocket("/ws/workbench/extract")
    @app.websocket("/ws/workbench/review")
    @app.websocket("/ws/workbench")
    async def stream(ws: WebSocket):
        await ws.accept()
        source_service = (
            service.review_player
            if ws.url.path.endswith("/review")
            else service.extract_player
            if ws.url.path.endswith("/extract")
            else service
        )
        if source_service is None:
            await ws.close(code=4404)
            return
        last = None
        try:
            while not app.state.stopping:
                available = tuple(source_service.frames)
                frame = available[-1] if available else None
                payload = {"state": source_service.state(frame)}
                if frame is not None and frame is not last:
                    last = frame
                    encoded = await asyncio.to_thread(encode_frame_jpeg, frame)
                    payload["image"] = base64.b64encode(encoded).decode("ascii")
                await ws.send_json(payload)
                await asyncio.sleep(0.03)
        except (WebSocketDisconnect, OSError, RuntimeError):
            return
