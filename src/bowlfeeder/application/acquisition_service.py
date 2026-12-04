"""Single-owner acquisition orchestration with injected source and Pipeline factories."""

import json
import shutil
import threading
import time
from collections import deque
from math import isfinite
from pathlib import Path
from uuid import uuid4


class Lease:
    def __init__(self, source, camera):
        self.source, self.camera = source, camera

    def open(self):
        if self.camera:
            self.source.open()

    def read(self):
        return self.source.read()

    def close(self):
        if self.camera:
            self.source.pause_acquisition()


class AcquisitionService:
    def __init__(
        self, discovery, camera_factory, video_factory, pipeline_factory, recorder_factory=None
    ):
        self.discovery, self.camera_factory = discovery, camera_factory
        self.video_factory, self.pipeline_factory = video_factory, pipeline_factory
        self.recorder_factory = recorder_factory
        self.recorder = self.last_recorder = None
        self.record_lock = threading.RLock()
        self.record_job = None
        self.record_cancel = threading.Event()
        self.record_deadline = None
        self.review_root = self.review_player = self.review = None
        self.extract_player = None
        self.lock = threading.RLock()
        self.frames = deque(maxlen=2)
        self.camera = self.video = None
        self.device = None
        self.mode = "offline"
        self.acquisition = "IDLE"
        self.error = None
        self.worker = None
        self.stop_event = threading.Event()
        self.acquired = 0
        self.started = 0
        self.single = False
        self.metadata = {}
        self.inference = None
        self.inference_lock = None
        self.overlays = deque(maxlen=3)
        self.processing_seconds = 0.0
        self.processing_frames = 0
        self.inference_run = None

    def begin_inference_run(self, index):
        self.processing_seconds, self.processing_frames = 0.0, 0
        self.inference_run = dict(
            status="Loading",
            start_frame=index,
            total=max(0, self.metadata.get("total_frames", 0) - index)
            if self.mode == "offline"
            else 0,
            video_time_s=None,
            started=time.monotonic(),
            elapsed_s=0.0,
        )

    def run_inference(self, configuration):
        with self.lock:
            if self.mode == "offline" and self.video is None:
                raise RuntimeError("Open an offline video first")
            if self.mode == "online" and self.camera is None:
                raise RuntimeError("Connect a camera first")
            if self.recorder:
                raise RuntimeError("Stop recording before starting inference")
            self.stop()
            index = self.frames[-1].stamp.sequence if self.frames else 0
            if self.mode == "offline":
                self.video.seek(index)
            else:
                index = 0
            self.inference = dict(configuration)
            self.begin_inference_run(index)
            self.frames.clear()
            self.overlays.clear()
            self.start()

    def stop_inference(self):
        with self.lock:
            self.stop()
            self.inference = None
            if self.inference_run:
                self.inference_run["status"] = "Stopped"
            self.overlays.clear()

    def on_processing_duration(self, seconds):
        if not self.inference:
            return
        self.processing_seconds += seconds
        self.processing_frames += 1

    def connect(self, index):
        with self.lock:
            if self.camera:
                raise RuntimeError("Disconnect the current camera first")
            devices = self.discovery()["devices"]
            device = next((d for d in devices if d["index"] == index), None)
            if not device or not device["reachable"]:
                raise ValueError("Camera is not reachable")
            camera = self.camera_factory(index)
            try:
                camera.connect()
            except BaseException:
                camera.close()
                raise
            self.camera, self.device = camera, {**device, **camera.metadata()}
            return self.state()

    def stop(self):
        self.stop_event.set()
        if self.worker and self.worker is not threading.current_thread():
            self.worker.join(25)
            if self.worker.is_alive():
                raise RuntimeError("Acquisition worker did not stop")
        self.stop_recording()
        if self.acquisition != "ERROR":
            self.acquisition = "IDLE"

    def disconnect(self):
        with self.lock:
            self.stop()
            if self.camera:
                self.camera.close()
            self.camera = None
            self.device = None
            if self.mode == "online":
                self.mode = "offline"
                self.frames.clear()

    def select_mode(self, mode):
        with self.lock:
            if mode not in ("offline", "online"):
                raise ValueError("Unknown source mode")
            if mode == "online" and not self.camera:
                raise RuntimeError("Connect a camera before selecting Online")
            self.stop()
            self.inference = None
            self.overlays.clear()
            self.mode = mode
            self.inference_run = None
            self.frames.clear()

    def open_video(self, path):
        with self.lock:
            self.select_mode("offline")
            if self.video:
                self.video.close()
            self.video = self.video_factory(path)
            try:
                self.video.open()
                self.metadata = self.video.metadata()
                self.seek(0)
            except BaseException:
                self.video.close()
                self.video = None
                raise
            return self.state()

    def close_video(self):
        with self.lock:
            self.stop()
            self.inference = None
            self.inference_run = None
            self.overlays.clear()
            if self.video:
                self.video.close()
                self.video = None
            self.metadata = {}
            self.frames.clear()

    def seek(self, index):
        with self.lock:
            if self.mode != "offline" or not self.video:
                raise RuntimeError("Open an offline video first")
            self.stop()
            self.frames.clear()
            self.overlays.clear()
            self.video.seek(index)
            if self.inference:
                self.begin_inference_run(index)
            self.start(single=True)

    def start(self, single=False):
        with self.lock:
            if self.worker and self.worker.is_alive():
                raise RuntimeError("Acquisition already running")
            source = self.camera if self.mode == "online" else self.video
            if source is None:
                raise RuntimeError("No active source")
            self.stop_event.clear()
            self.acquisition, self.error, self.single = "STARTING", None, single
            self.acquired, self.started = 0, time.monotonic()
            if not self.inference:
                self.processing_seconds, self.processing_frames = 0.0, 0
            elif not self.inference_run or self.inference_run["status"] in ("Done", "Stopped"):
                self.begin_inference_run(self.frames[-1].stamp.sequence if self.frames else 0)
            if self.inference_run and self.inference:
                self.inference_run["status"] = "Loading"

            def work():
                gpu_lock = self.inference_lock if self.inference else None
                acquired_gpu = False
                try:
                    if gpu_lock:
                        acquired_gpu = gpu_lock.acquire(blocking=False)
                        if not acquired_gpu:
                            raise RuntimeError("GPU is busy; wait for the other AI job")
                    self.acquisition = "RUNNING"
                    self.pipeline_factory(source, Lease(source, self.mode == "online"), self).run()
                    if self.mode == "offline" and not self.single and not self.stop_event.is_set():
                        if self.inference_run and self.inference:
                            self.inference_run["status"] = "Done"
                        # Natural EOF: preview frame zero via Pipeline, then leave the
                        # decoder at zero so the next Play processes that frame too.
                        configuration = self.inference
                        totals = self.processing_seconds, self.processing_frames, self.acquired
                        self.inference, self.single = None, True
                        self.overlays.clear()
                        source.seek(0)
                        try:
                            self.pipeline_factory(source, Lease(source, False), self).run()
                            source.seek(0)
                        finally:
                            self.inference = configuration
                            self.single = False
                            self.processing_seconds, self.processing_frames, self.acquired = totals
                    self.acquisition = "IDLE"
                except Exception as exc:
                    if self.inference_run and self.inference:
                        self.inference_run["status"] = "Error"
                    self.error, self.acquisition = str(exc), "ERROR"
                    if self.mode == "online":
                        source.close()
                        self.camera = self.device = None
                        self.mode = "offline"
                    self.frames.clear()
                finally:
                    if self.inference_run and self.inference:
                        if self.inference_run["status"] not in ("Done", "Error"):
                            self.inference_run["status"] = "Paused"
                        self.inference_run["elapsed_s"] = (
                            time.monotonic() - self.inference_run["started"]
                        )
                        self.inference_run.update(
                            processed_frames=self.processing_frames,
                            processing_seconds=self.processing_seconds,
                        )
                    if acquired_gpu:
                        gpu_lock.release()
                    self.stop_recording()

            self.worker = threading.Thread(target=work, daemon=True)
            self.worker.start()

    def on_step(self, frame, *unused):
        boxes = []
        if self.inference and unused:
            if self.inference_run:
                self.inference_run.update(status="Running", video_time_s=frame.stamp.source_time_s)
            boxes = [
                dict(
                    x=d.box.x_min,
                    y=d.box.y_min,
                    width=d.box.x_max - d.box.x_min,
                    height=d.box.y_max - d.box.y_min,
                    label=d.model_label,
                    confidence=d.score,
                )
                for d in unused[0].items
            ]
        self.overlays.append((frame, boxes))
        self.frames.append(frame)
        recorder = self.recorder
        if recorder and (self.record_deadline is None or time.monotonic() < self.record_deadline):
            recorder.accept(frame)
        self.acquired += 1
        if self.single:
            self.stop_event.set()
        elif self.mode == "offline" and not self.inference:
            self.stop_event.wait(1 / (self.metadata.get("source_fps") or 30))

    def start_recording(self, path, fps, scheduled=False):
        with self.record_lock:
            if self.review and self.review["state"] in ("recording", "ready"):
                raise RuntimeError("Save or discard the pending clip before recording again")
            if not scheduled and self.record_job and self.record_job["phase"] == "waiting":
                raise RuntimeError("Cancel the pending recording first")
            if (
                self.mode != "online"
                or self.acquisition != "RUNNING"
                or not self.frames
                or self.stop_event.is_set()
            ):
                raise RuntimeError("Start Live before recording")
            if self.recorder:
                raise RuntimeError("Recording already active")
            if not self.recorder_factory or not 1 <= fps <= 240:
                raise ValueError("Recording FPS must be between 1 and 240")
            destination = Path(path)
            if self.review_root is not None:
                identity = uuid4().hex
                path = self.review_root / identity / destination.name
            self.recorder = self.recorder_factory(path, fps, self.frames[-1].geometry)
            if self.review_root is not None:
                self.review = dict(
                    id=identity,
                    state="recording",
                    draft_path=str(path),
                    target_path=str(destination),
                    error=None,
                )
                self.recorder.record_metadata = dict(
                    review_id=identity, intended_destination=str(destination)
                )
            return self.recorder.status()

    def schedule_recording(self, path_factory, delay_s, duration_s):
        if not all(isfinite(v) for v in (delay_s, duration_s)):
            raise ValueError("Recording times must be finite")
        if not 0 <= delay_s <= 3600 or not 0 < duration_s <= 3600:
            raise ValueError("Delay: 0–3600 seconds; duration: above 0, up to 3600 seconds")
        with self.record_lock:
            if self.review and self.review["state"] in ("recording", "ready"):
                raise RuntimeError("Save or discard the pending clip first")
            if self.recorder or (self.record_job and self.record_job["phase"] == "waiting"):
                raise RuntimeError("Recording or countdown already active")
            if self.mode != "online" or self.acquisition != "RUNNING" or self.stop_event.is_set():
                raise RuntimeError("Start Live before scheduling a recording")
            cancel = self.record_cancel = threading.Event()
            job = self.record_job = dict(
                phase="waiting",
                delay_s=delay_s,
                duration_s=duration_s,
                start_at=time.monotonic() + delay_s,
                error=None,
            )

            def run():
                try:
                    if cancel.wait(delay_s):
                        return
                    with self.record_lock:
                        if cancel.is_set() or self.record_job is not job:
                            return
                        fps = self.state()["acquisition_fps"]
                        if not fps:
                            raise RuntimeError("Capture FPS unavailable")
                        path = path_factory()
                        self.start_recording(path, fps, scheduled=True)
                        job.update(phase="recording", path=str(path), started_at=time.monotonic())
                        self.record_deadline = job["started_at"] + duration_s
                        self.recorder.record_metadata.update(
                            requested_delay_s=delay_s, requested_duration_s=duration_s
                        )
                    if not cancel.wait(duration_s):
                        with self.record_lock:
                            if self.record_job is job and not cancel.is_set():
                                self.stop_recording(completed=True)
                except Exception as exc:
                    with self.record_lock:
                        job.update(phase="error", error=str(exc))
                        if self.recorder:
                            self.stop_recording()

            threading.Thread(target=run, daemon=True).start()
            return self.schedule_state()

    def schedule_state(self):
        job = self.record_job
        if not job:
            return None
        result = dict(job)
        now = time.monotonic()
        result["remaining_s"] = (
            max(0, job["start_at"] - now)
            if job["phase"] == "waiting"
            else (
                max(0, job.get("started_at", now) + job["duration_s"] - now)
                if job["phase"] == "recording"
                else 0
            )
        )
        return result

    def stop_recording(self, completed=False):
        with self.record_lock:
            self.record_cancel.set()
            job = self.record_job
            if job and job["phase"] in ("waiting", "recording"):
                job["phase"] = "finalizing" if self.recorder else "cancelled"
            recorder, self.recorder = self.recorder, None
            if recorder:
                recorder.close()
                self.last_recorder = recorder
                if self.review and self.review["state"] == "recording":
                    self.review.update(
                        state="ready",
                        **{k: recorder.status().get(k) for k in ("written", "dropped", "error")},
                    )
                if job and job["phase"] == "finalizing":
                    job["phase"] = "completed" if completed else "cancelled"
                if job and recorder.status().get("error"):
                    job.update(phase="error", error=recorder.status()["error"])
            self.record_deadline = None
            return self.last_recorder.status() if self.last_recorder else {"active": False}

    def attach_review_storage(self, root, player):
        self.review_root, self.review_player = Path(root), player
        # Read existing drafts only. Never create a directory during app startup.
        if self.review_root.is_dir():
            for manifest in sorted(self.review_root.glob("*/*.manifest.json")):
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                    identity = data["review_id"]
                    if manifest.parent.name != identity:
                        continue
                    path = manifest.with_name(manifest.name.removesuffix(".manifest.json") + ".avi")
                    if not path.is_file():
                        continue
                    self.review = dict(
                        id=identity,
                        state="ready",
                        draft_path=str(path),
                        target_path=data["intended_destination"],
                        written=data.get("written", 0),
                        dropped=data.get("dropped", 0),
                        error=data.get("error"),
                    )
                    break
                except (OSError, ValueError, KeyError):
                    continue

    def open_review(self, identity):
        with self.record_lock:
            clip = self._review_clip(identity)
            if not self.review_player:
                raise RuntimeError("Preview player unavailable")
            self.review_player.open_video(Path(clip["draft_path"]))
            return dict(clip)

    def _review_clip(self, identity):
        if not self.review or self.review["id"] != identity or self.review["state"] != "ready":
            raise RuntimeError("No finalized clip waiting for review")
        draft = Path(self.review["draft_path"]).resolve()
        if draft.parent.parent != self.review_root.resolve() or draft.parent.name != identity:
            raise RuntimeError("Invalid recording draft location")
        return self.review

    def finish_review(self, identity, destination=None):
        with self.record_lock:
            clip = self._review_clip(identity)
            if self.review_player:
                self.review_player.close_video()
            draft = Path(clip["draft_path"])
            sources = [
                draft,
                draft.with_suffix(".timestamps.jsonl"),
                draft.with_suffix(".manifest.json"),
            ]
            if destination is not None:
                target = Path(destination)
                if not target.is_absolute() or target.suffix.lower() != ".avi":
                    raise ValueError("Choose an absolute AVI destination")
                if target.resolve().is_relative_to(self.review_root.resolve()):
                    raise ValueError("Final destination must be outside temp_draft/videos")
                targets = [
                    target,
                    target.with_suffix(".timestamps.jsonl"),
                    target.with_suffix(".manifest.json"),
                ]
                if any(p.exists() for p in targets):
                    raise FileExistsError("Destination exists; choose a different folder or name")
                target.parent.mkdir(parents=True, exist_ok=True)
                created = []
                try:
                    for source, output in zip(sources, targets):
                        with output.open("xb") as handle:
                            created.append(output)
                            if source.suffix == ".json":
                                metadata = json.loads(source.read_text(encoding="utf-8"))
                                metadata["path"] = str(target)
                                metadata["review_accepted"] = True
                                handle.write(json.dumps(metadata, indent=2).encode())
                            else:
                                with source.open("rb") as content:
                                    shutil.copyfileobj(content, handle, length=1024 * 1024)
                except BaseException:
                    for output in created:
                        output.unlink(missing_ok=True)
                    raise
                clip.update(state="saved", target_path=str(target))
            else:
                clip["state"] = "discarded"
            # Only this recording's three files; never recursively remove unknown contents.
            for source in sources:
                source.unlink(missing_ok=True)
            try:
                draft.parent.rmdir()
            except OSError:
                pass
            return dict(clip)

    def should_stop(self):
        return self.stop_event.is_set()

    def wait_if_paused(self):
        pass

    def settings(self, values=None):
        with self.lock:
            if not self.camera:
                raise RuntimeError("Camera not connected")
            if self.acquisition in ("RUNNING", "STARTING"):
                raise RuntimeError("Stop acquisition before changing or reading settings")
            if values is None:
                return self.camera.settings()
            result = self.camera.apply_settings(values)
            # A real fresh preview through the same Pipeline, not a CSS simulation.
            self.mode = "online"
            self.start(single=True)
            self.worker.join(5)
            if self.worker.is_alive():
                self.stop()
                raise RuntimeError("Preview timed out; check trigger mode")
            if self.error:
                raise RuntimeError(self.error)
            return result

    def state(self, frame=None):
        snapshot = tuple(self.frames)
        frame = frame if frame is not None else (snapshot[-1] if snapshot else None)
        return {
            "inference": {
                "run": {
                    **self.inference_run,
                    "elapsed_s": (
                        time.monotonic() - self.inference_run["started"]
                        if self.inference_run["status"] in ("Loading", "Running")
                        else self.inference_run["elapsed_s"]
                    ),
                }
                if self.inference_run
                else None,
                "configuration": self.inference,
                "processing_fps": self.processing_frames / self.processing_seconds
                if self.processing_seconds
                else None,
                "processed_frames": self.processing_frames,
                "boxes": next((b for f, b in reversed(tuple(self.overlays)) if f is frame), []),
            },
            "record_schedule": self.schedule_state(),
            "record_review": dict(self.review) if self.review else None,
            "recording": (self.recorder or self.last_recorder).status()
            if (self.recorder or self.last_recorder)
            else None,
            "mode": self.mode,
            "connection": "CONNECTED" if self.camera else "DISCONNECTED",
            "device": self.device,
            "acquisition": self.acquisition,
            "error": self.error,
            "metadata": self.metadata if self.mode == "offline" else self.device or {},
            "acquired_frames": self.acquired,
            "acquisition_fps": self.acquired / max(0.001, time.monotonic() - self.started)
            if self.acquired and self.acquisition == "RUNNING"
            else None,
            "frame": {
                "id": frame.stamp.sequence,
                "session_id": frame.stamp.session_id,
                "source_type": self.mode,
                "source_id": frame.stamp.source_id,
                "timestamp_s": frame.stamp.source_time_s,
                "timestamp_basis": frame.stamp.timestamp_basis.value,
                "acquired_monotonic_ns": frame.stamp.acquired_monotonic_ns,
                "width": frame.geometry.width,
                "height": frame.geometry.height,
                "pixel_format": frame.geometry.pixel_format.value,
                "image_transforms": frame.geometry.transforms,
            }
            if frame
            else None,
        }

    def shutdown(self):
        if self.extract_player:
            self.extract_player.shutdown()
        if self.review_player:
            self.review_player.shutdown()
        self.disconnect()
        if self.video:
            self.video.close()
