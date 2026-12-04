"""Local class-agnostic SAM proposals; never saves labels or acquires frames."""

import gc
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4


class SAMBoxProposer:
    def __init__(self, checkpoint: Path, runtime: Path):
        self.checkpoint = Path(checkpoint)
        self.runtime = Path(runtime)
        self.lock = threading.Lock()
        self.predictor = None

    def status(self):
        return {
            "available": self.checkpoint.is_file(),
            "model": "SAM 2.1 Tiny",
            "loaded": self.predictor is not None,
        }

    def unload_locked(self):
        """Caller holds the shared GPU lock; release SAM before a training worker."""
        if self.predictor is not None:
            self.predictor = None
            gc.collect()
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def _load(self):
        if not self.checkpoint.is_file():
            raise RuntimeError("SAM checkpoint is missing; no automatic download is performed")
        self.runtime.mkdir(parents=True, exist_ok=True)
        for key, value in {
            "YOLO_CONFIG_DIR": str(self.runtime),
            "YOLO_OFFLINE": "true",
            "YOLO_AUTOINSTALL": "false",
            "TORCH_HOME": str(self.runtime / "torch"),
            "TORCHINDUCTOR_CACHE_DIR": str(self.runtime / "inductor"),
            "CUDA_CACHE_PATH": str(self.runtime / "cuda"),
            "PYTHONDONTWRITEBYTECODE": "1",
        }.items():
            os.environ[key] = value
        import torch
        from ultralytics import settings
        from ultralytics.models.sam.predict import SAM2Predictor

        settings.update(
            {
                "sync": False,
                "runs_dir": str(self.runtime),
                "weights_dir": str(self.checkpoint.parent),
                "datasets_dir": str(self.runtime),
                "hub": False,
            }
        )

        class SmallBatchPredictor(SAM2Predictor):
            def generate(self, im, *args, **kwargs):
                kwargs.update(
                    points_stride=16,
                    points_batch_size=8,
                    conf_thres=0.8,
                    stability_score_thresh=0.92,
                )
                return super().generate(im, *args, **kwargs)

        self.predictor = SmallBatchPredictor(
            overrides={
                "model": str(self.checkpoint),
                "device": "0" if torch.cuda.is_available() else "cpu",
                "imgsz": 1024,
                "save": False,
                "save_txt": False,
                "save_crop": False,
                "show": False,
                "visualize": False,
                "verbose": False,
                "project": str(self.runtime),
                "name": "inference",
                "exist_ok": True,
            }
        )

    def propose(self, image_path, point=None):
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("SAM is processing another image; try again when it finishes")
        started = time.monotonic()
        try:
            import cv2
            import numpy as np

            image = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError("Cannot decode the selected image")
            if self.predictor is None:
                self._load()
            self.predictor.reset_image()
            prompts = {"points": [point], "labels": [1]} if point else {}
            results = self.predictor(source=image, stream=False, **prompts)
            height, width = image.shape[:2]
            boxes = []
            for result in results:
                if result.boxes is None:
                    continue
                for box, score in zip(
                    result.boxes.xyxy.cpu().tolist(), result.boxes.conf.cpu().tolist(), strict=True
                ):
                    x1, y1, x2, y2 = box
                    x1, y1 = max(0, x1), max(0, y1)
                    x2, y2 = min(width, x2), min(height, y2)
                    area = (x2 - x1) * (y2 - y1)
                    if area < width * height * 0.0002 or area > width * height * 0.9:
                        continue
                    boxes.append(dict(x=x1, y=y1, width=x2 - x1, height=y2 - y1, quality=score))
            boxes.sort(key=lambda b: b["quality"], reverse=True)
            return {
                "model": "SAM 2.1 Tiny",
                "proposals": boxes[:80],
                "elapsed_s": round(time.monotonic() - started, 2),
                "device": str(self.predictor.device),
                "width": width,
                "height": height,
            }
        finally:
            if self.predictor is not None:
                self.predictor.reset_image()
            self.lock.release()


class SeedLearning:
    """Versioned reviewed-label snapshots and isolated, single-GPU learning jobs."""

    def __init__(self, root, sam):
        self.root = Path(root)
        self.sam = sam
        self.process = None
        self.task = None
        self.log_stream = None

    def running(self):
        return self.process is not None and self.process.poll() is None

    @staticmethod
    def read_json(path):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @staticmethod
    def write_json(path, value):
        Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

    def models(self, project):
        result = []
        for folder in (Path(project) / "training").glob("*"):
            if folder.is_symlink():
                continue
            manifest = self.read_json(folder / "manifest.json")
            progress = self.read_json(folder / "progress.json")
            if progress.get("status") == "completed" and (folder / "fit/weights/last.pt").is_file():
                result.append(
                    {
                        "id": folder.name,
                        "name": folder.name
                        if folder.name.startswith("yolo11n_")
                        else "yolo11n_"
                        + datetime.fromtimestamp(
                            int(folder.name.split("_")[1]) / 1e9,
                            timezone(timedelta(hours=7)),
                        ).strftime("%d%m%y_%H%M%S")
                        + f"_{len(manifest.get('images', []))}img",
                        "images": len(manifest.get("images", [])),
                        "created_at_ns": manifest.get("created_at_ns", folder.stat().st_mtime_ns),
                        "classes": manifest.get("classes", []),
                        "evaluation": "seed fitting only; no independent validation",
                    }
                )
        return sorted(result, key=lambda item: item["created_at_ns"], reverse=True)

    def state(self, project):
        if self.process is not None and self.process.poll() is not None:
            if self.log_stream is not None:
                self.log_stream.close()
                self.log_stream = None
            progress = self.read_json(self.task["progress"])
            if progress.get("status") in ("running", "starting"):
                progress.update(
                    status="error",
                    message=f"Worker exited ({self.process.returncode}). Open the run log TXT "
                    "for details; reduce image size or review the dataset before retrying.",
                )
                self.write_json(self.task["progress"], progress)
        active = None
        if self.task and str(Path(project).resolve()) == self.task["project"]:
            active = self.read_json(self.task["progress"])
            active.update(kind=self.task["kind"], task_id=self.task["id"])
        proposals = {}
        # Completed batch suggestions survive a page/backend restart, but remain proposals.
        for path in sorted(
            (Path(project) / "training").glob("*/autolabel_*.json"),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        ):
            data = self.read_json(path)
            if data.get("status") in ("completed", "cancelled"):
                for image_id, result in data.get("results", {}).items():
                    proposals.setdefault(image_id, result)
        return {
            "active": active,
            "models": self.models(project),
            "proposals": proposals,
            "gpu_busy": self.running(),
            "base_ready": (self.root / "models/annotation/yolo11n.pt").is_file(),
        }

    def _launch(self, project, kind, spec, progress):
        self.sam.unload_locked()
        if self.log_stream is not None:
            self.log_stream.close()
        self.log_stream = (spec.parent / (spec.stem + "_log.txt")).open("w", encoding="utf-8")
        self.task = {
            "id": spec.stem,
            "kind": kind,
            "progress": str(progress),
            "project": str(Path(project).resolve()),
        }
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.process = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "bowlfeeder.vision.annotation_assist",
                    kind,
                    str(spec),
                ],
                cwd=self.root,
                stdout=self.log_stream,
                stderr=subprocess.STDOUT,
                env=env,
                creationflags=flags,
            )
        except OSError as exc:
            self.log_stream.close()
            self.log_stream = None
            self.write_json(
                progress,
                {
                    "status": "error",
                    "message": f"Cannot start worker: {exc}. "
                    "Check the Python environment and run folder permissions.",
                },
            )
            raise
        self.task = {
            "id": spec.stem,
            "kind": kind,
            "progress": str(progress),
            "project": str(Path(project).resolve()),
        }
        return self.state(project)

    def start_training(self, project, classes, reviewed, epochs=20, imgsz=640, parent_model=None):
        if type(epochs) is not int or not 1 <= epochs <= 100:
            raise ValueError("Epochs must be between 1 and 100")
        if not reviewed or not any(row["boxes"] for row in reviewed):
            raise ValueError(
                "Save at least one image as Reviewed with an object box, then retry Train"
            )
        if not classes:
            raise ValueError("Add at least one class before training")
        checkpoint = self.root / "models/annotation/yolo11n.pt"
        if parent_model is not None:
            parent = next((m for m in self.models(project) if m["id"] == parent_model), None)
            if parent is None:
                raise ValueError("Choose a completed model from this project before Update model")

            def signature(rows):
                return [(c["id"], c["name"]) for c in rows]

            if signature(parent["classes"]) != signature(classes):
                raise ValueError("Classes changed. Use Train YOLO11n to create a fresh model first")
            checkpoint = Path(project) / "training" / parent_model / "fit/weights/last.pt"
        if not checkpoint.is_file():
            raise ValueError("Base detector weights are not available")
        if not self.sam.lock.acquire(blocking=False):
            raise RuntimeError("Another AI job is using the GPU")
        try:
            if self.running():
                raise RuntimeError("Wait for or cancel the active learning job")
            project = Path(project)
            created_at_ns = time.time_ns()
            name = (
                "yolo11n_"
                + datetime.fromtimestamp(
                    created_at_ns / 1e9, timezone(timedelta(hours=7))
                ).strftime("%d%m%y_%H%M%S")
                + f"_{len(reviewed)}img"
            )
            folder = project / "training" / name
            if folder.exists():
                raise ValueError("A model with this timestamp exists; wait one second and retry")
            (folder / "images").mkdir(parents=True)
            (folder / "labels").mkdir()
            mapping = {item["id"]: index for index, item in enumerate(classes)}
            snapshot = []
            for row in reviewed:
                content = Path(row["path"]).read_bytes()
                image = folder / "images" / (row["id"] + Path(row["path"]).suffix.lower())
                image.write_bytes(content)
                lines = []
                for box in row["boxes"]:
                    x, y, w, h = (box[key] for key in ("x", "y", "width", "height"))
                    if (
                        box["class_id"] not in mapping
                        or min(x, y) < 0
                        or min(w, h) <= 0
                        or x + w > row["width"]
                        or y + h > row["height"]
                    ):
                        raise ValueError("Reviewed labels contain an invalid class or box")
                    lines.append(
                        f"{mapping[box['class_id']]} {(x + w / 2) / row['width']:.8f} "
                        f"{(y + h / 2) / row['height']:.8f} "
                        f"{w / row['width']:.8f} {h / row['height']:.8f}"
                    )
                (folder / "labels" / (row["id"] + ".txt")).write_text(
                    "\n".join(lines), encoding="utf-8"
                )
                snapshot.append(
                    {
                        "id": row["id"],
                        "filename": Path(row["path"]).name,
                        "sha256": hashlib.sha256(content).hexdigest(),
                        "boxes": row["boxes"],
                        "provenance": row.get("provenance"),
                    }
                )
            import yaml

            (folder / "data.yaml").write_text(
                yaml.safe_dump(
                    {
                        "path": str(folder.resolve()),
                        "train": "images",
                        "val": "images",
                        "names": {i: c["name"] for i, c in enumerate(classes)},
                    }
                ),
                encoding="utf-8",
            )
            manifest = {
                "classes": classes,
                "created_at_ns": created_at_ns,
                "images": snapshot,
                "epochs": epochs,
                "imgsz": imgsz,
                "parent_pid": os.getpid(),
                "runtime": str(self.root / "models/annotation/runtime"),
                "base": str(checkpoint),
                "parent_model": parent_model,
                "initial_weights_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                "evaluation": "seed fitting; validation disabled",
            }
            self.write_json(folder / "manifest.json", manifest)
            self.write_json(
                folder / "progress.json",
                {
                    "status": "starting",
                    "epoch": 0,
                    "epochs": epochs,
                    "message": "Preparing seed training",
                },
            )
            return self._launch(
                project, "train", folder / "manifest.json", folder / "progress.json"
            )
        finally:
            self.sam.lock.release()

    def start_autolabel(self, project, model_id, images, confidence=0.35):
        if model_id not in {m["id"] for m in self.models(project)}:
            raise ValueError("Choose a completed model from this project")
        if not images:
            raise ValueError("No non-Reviewed images remain. Add images before running Auto Label")
        if not 0.05 <= confidence <= 0.95:
            raise ValueError("Confidence must be between 0.05 and 0.95")
        if not self.sam.lock.acquire(blocking=False):
            raise RuntimeError("Another AI job is using the GPU")
        try:
            if self.running():
                raise RuntimeError("Wait for or cancel the active learning job")
            folder = Path(project) / "training" / model_id
            task_id = "autolabel_" + str(time.time_ns()) + "_" + uuid4().hex[:8]
            spec = folder / (task_id + "_spec.json")
            progress = folder / (task_id + ".json")
            self.write_json(
                spec,
                {
                    "model": str(folder / "fit/weights/last.pt"),
                    "classes": self.read_json(folder / "manifest.json")["classes"],
                    "images": images,
                    "confidence": confidence,
                    "progress": str(progress),
                    "runtime": str(self.root / "models/annotation/runtime"),
                    "model_id": model_id,
                },
            )
            self.write_json(
                progress,
                {"status": "starting", "processed": 0, "total": len(images), "results": {}},
            )
            return self._launch(project, "label", spec, progress)
        finally:
            self.sam.lock.release()

    def shutdown(self):
        if self.running():
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
            progress = self.read_json(self.task["progress"])
            progress.update(status="cancelled", message="Job cancelled; reviewed labels unchanged")
            self.write_json(self.task["progress"], progress)
        if self.log_stream is not None:
            self.log_stream.close()
            self.log_stream = None


def seed_runtime(runtime):
    """Configure approved local cache locations before importing model libraries."""
    runtime = Path(runtime)
    runtime.mkdir(parents=True, exist_ok=True)
    for key, value in {
        "YOLO_CONFIG_DIR": str(runtime),
        "YOLO_OFFLINE": "true",
        "YOLO_AUTOINSTALL": "false",
        "TORCH_HOME": str(runtime / "torch"),
        "CUDA_CACHE_PATH": str(runtime / "cuda"),
        "TORCHINDUCTOR_CACHE_DIR": str(runtime / "inductor"),
        "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }.items():
        os.environ[key] = value
    from ultralytics import settings

    settings.update(
        {
            "sync": False,
            "hub": False,
            "runs_dir": str(runtime),
            "datasets_dir": str(runtime),
            "weights_dir": str(runtime.parent),
            **{
                key: False
                for key in (
                    "clearml",
                    "comet",
                    "dvc",
                    "mlflow",
                    "neptune",
                    "raytune",
                    "tensorboard",
                    "wandb",
                )
            },
        }
    )


def run_seed_worker(kind, spec_path):
    """Worker entry: training/inference writes only explicitly approved run artifacts."""
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    progress = spec_path.parent / "progress.json" if kind == "train" else Path(spec["progress"])
    try:
        seed_runtime(spec["runtime"])
        import cv2
        import numpy as np
        import torch
        from ultralytics import YOLO

        device = 0 if torch.cuda.is_available() else "cpu"
        if kind == "train":
            from ultralytics.data import dataset
            from ultralytics.models.yolo.detect import DetectionTrainer

            # Scanning does not need additional .cache files beyond the approved snapshot types.
            dataset.save_dataset_cache_file = lambda prefix, path, data, version: data.update(
                version=version
            )

            class SeedTrainer(DetectionTrainer):
                def validate(self):
                    # No independent holdout: do not report leaked validation metrics.
                    fitness = float(self.epoch + 1)
                    self.best_fitness = fitness
                    return {}, fitness

                def final_eval(self):
                    pass

            model = YOLO(spec["base"])

            def epoch_end(trainer):
                losses = trainer.tloss.detach().cpu().tolist()
                SeedLearning.write_json(
                    progress,
                    {
                        "status": "running",
                        "epoch": trainer.epoch + 1,
                        "epochs": trainer.epochs,
                        "losses": losses,
                        "message": "Seed fitting only; no held-out accuracy measured",
                    },
                )

            model.add_callback("on_fit_epoch_end", epoch_end)
            model.train(
                trainer=SeedTrainer,
                data=str(spec_path.parent / "data.yaml"),
                epochs=spec["epochs"],
                imgsz=spec["imgsz"],
                batch=2,
                workers=0,
                device=device,
                amp=False,
                val=False,
                plots=False,
                cache=False,
                save=True,
                save_period=-1,
                project=str(spec_path.parent),
                name="fit",
                exist_ok=False,
                verbose=False,
                patience=spec["epochs"] + 1,
                close_mosaic=0,
                seed=0,
            )
            model_path = spec_path.parent / "fit/weights/last.pt"
            if not model_path.is_file():
                raise RuntimeError("Training ended without a saved model")
            SeedLearning.write_json(
                progress,
                {
                    "status": "completed",
                    "epoch": spec["epochs"],
                    "epochs": spec["epochs"],
                    "model": str(model_path),
                    "message": "Seed model ready for prelabelling; not independently validated",
                },
            )
        elif kind == "label":
            model = YOLO(spec["model"])
            results = {}
            for row in spec["images"]:
                content = Path(row["path"]).read_bytes()
                digest = hashlib.sha256(content).hexdigest()
                if digest != row["sha256"]:
                    results[row["id"]] = {"error": "Image changed; skipped"}
                else:
                    image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
                    prediction = model.predict(
                        source=image,
                        device=device,
                        conf=spec["confidence"],
                        imgsz=640,
                        save=False,
                        save_txt=False,
                        save_crop=False,
                        show=False,
                        verbose=False,
                        project=spec["runtime"],
                        name="seed_inference",
                        exist_ok=True,
                    )[0]
                    boxes = []
                    for value in prediction.boxes.data.cpu().tolist():
                        x1, y1, x2, y2, score, class_index = value
                        class_id = spec["classes"][int(class_index)]["id"]
                        boxes.append(
                            {
                                "x": max(0.0, x1),
                                "y": max(0.0, y1),
                                "width": min(float(image.shape[1]), x2) - max(0.0, x1),
                                "height": min(float(image.shape[0]), y2) - max(0.0, y1),
                                "class_id": class_id,
                                "confidence": score,
                                "source": spec["model_id"],
                            }
                        )
                    results[row["id"]] = {
                        "boxes": boxes,
                        "sha256": digest,
                        "model_id": spec["model_id"],
                    }
                SeedLearning.write_json(
                    progress,
                    {
                        "status": "running",
                        "processed": len(results),
                        "total": len(spec["images"]),
                        "results": results,
                    },
                )
            SeedLearning.write_json(
                progress,
                {
                    "status": "completed",
                    "processed": len(results),
                    "total": len(spec["images"]),
                    "results": results,
                    "message": "Proposals ready; review and Save labels explicitly",
                },
            )
        else:
            raise ValueError("Unknown worker operation")
        return 0
    except Exception as exc:
        SeedLearning.write_json(
            progress, {"status": "error", "message": f"{type(exc).__name__}: {exc}"}
        )
        raise


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("train", "label"):
        raise SystemExit(
            "Usage: python -m bowlfeeder.vision.annotation_assist train|label spec.json"
        )
    raise SystemExit(run_seed_worker(sys.argv[1], sys.argv[2]))
