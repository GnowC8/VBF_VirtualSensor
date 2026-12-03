"""Run lifecycle, non-blocking StepObserver, memory-bounded ring buffer, and explicit Save Run."""

import hashlib
import json
import logging
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter_ns
from typing import Any
from uuid import uuid4

import yaml

from bowlfeeder.application.pipeline import Pipeline, PipelineSummary
from bowlfeeder.application.runtime import RunConfig
from bowlfeeder.core.events import EventCorrelation, SensorEvent
from bowlfeeder.core.models import (
    CountSnapshot,
    Detections,
    FramePacket,
    TrackingStep,
)
from bowlfeeder.ui.presenter import serialize_correlation, serialize_event

PipelineFactory = Callable[[RunConfig, str, logging.Logger, Any, Any], Pipeline]


@dataclass(frozen=True, slots=True)
class StepRecord:
    run_id: str
    sequence: int
    frame: FramePacket
    detections: Detections
    step: TrackingStep
    events: tuple[SensorEvent, ...]
    correlations: tuple[EventCorrelation, ...]
    counts: CountSnapshot

    @property
    def byte_size(self) -> int:
        return len(self.frame.pixels)


class FrameRingBuffer:
    """Thread-safe ring buffer bounded by both frame count and pixel memory bytes."""

    def __init__(self, *, max_frames: int = 120, max_bytes: int = 128 * 1024 * 1024) -> None:
        if max_frames <= 0 or max_bytes <= 0:
            raise ValueError("max_frames and max_bytes must be positive")
        self._max_frames = max_frames
        self._max_bytes = max_bytes
        self._records: deque[StepRecord] = deque()
        self._by_seq: dict[int, StepRecord] = {}
        self._total_bytes = 0
        self._evicted_count = 0
        self._lock = threading.Lock()

    def append(self, record: StepRecord) -> None:
        with self._lock:
            self._records.append(record)
            self._by_seq[record.sequence] = record
            self._total_bytes += record.byte_size
            while self._records and (
                len(self._records) > self._max_frames or self._total_bytes > self._max_bytes
            ):
                oldest = self._records.popleft()
                self._by_seq.pop(oldest.sequence, None)
                self._total_bytes -= oldest.byte_size
                self._evicted_count += 1

    def get(self, sequence: int) -> StepRecord | None:
        with self._lock:
            return self._by_seq.get(sequence)

    def latest(self) -> StepRecord | None:
        with self._lock:
            return self._records[-1] if self._records else None

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "buffered_frames": len(self._records),
                "buffered_bytes": self._total_bytes,
                "evicted_frames": self._evicted_count,
                "oldest_sequence": self._records[0].sequence if self._records else -1,
                "latest_sequence": self._records[-1].sequence if self._records else -1,
            }


def _file_fingerprint(path_str: str | None) -> dict[str, Any] | None:
    if not path_str:
        return None
    path = Path(path_str)
    if not path.is_file():
        return {"path": str(path), "exists": False}
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "path": str(path),
        "exists": True,
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "sha256": digest.hexdigest(),
    }


def _capture_git_provenance(repo_root: Path | None) -> dict[str, Any]:
    if repo_root is None:
        return {"available": False}
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if commit.returncode != 0:
            return {"available": False}
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        dirty_lines = [line for line in status.stdout.splitlines() if line.strip()]
        return {
            "available": True,
            "commit": commit.stdout.strip(),
            "dirty": bool(dirty_lines),
            "dirty_files": dirty_lines[:100],
        }
    except (OSError, subprocess.SubprocessError):
        return {"available": False}


def _capture_start_provenance(config: RunConfig, repo_root: Path | None) -> dict[str, Any]:
    try:
        pkg_ver = version("bowlfeeder")
    except PackageNotFoundError:
        pkg_ver = "unknown"
    src_file = _file_fingerprint(getattr(config.source, "path", None))
    model_file = _file_fingerprint(
        config.vision.detector.model_path if config.vision.detector is not None else None
    )
    return {
        "package_version": pkg_ver,
        "git": _capture_git_provenance(repo_root),
        "source_file": src_file,
        "model_file": model_file,
    }


class RunSession:
    """One isolated run with frozen config, non-blocking StepObserver, and RunControl."""

    def __init__(
        self,
        *,
        run_id: str,
        config: RunConfig,
        config_yaml: str,
        pipeline_factory: PipelineFactory,
        repo_root: Path | None = None,
        max_buffer_frames: int = 120,
        max_buffer_bytes: int = 128 * 1024 * 1024,
        max_events: int = 50_000,
    ) -> None:
        self.run_id = run_id
        self.config = config
        self.config_yaml = config_yaml
        self._factory = pipeline_factory
        self._buffer = FrameRingBuffer(max_frames=max_buffer_frames, max_bytes=max_buffer_bytes)
        self._max_events = max_events
        self._events: list[dict[str, Any]] = []
        self._correlations: list[dict[str, Any]] = []
        self._events_lock = threading.Lock()
        self._preview_cond = threading.Condition()
        self._latest_preview: StepRecord | None = None
        self._preview_seq = -1

        self._ctrl_cond = threading.Condition()
        self._stop_requested = False
        self._paused = False
        self._step_allowance = 0
        self._preview_paused = False

        self.status = "created"
        self.error: str | None = None
        self.event_limit_reached = False
        self.frames_processed = 0
        self.last_counts = CountSnapshot(run_id=run_id, ok=0, ng=0, unknown=0)
        self.summary: PipelineSummary | None = None
        self.elapsed_s = 0.0
        self._start_provenance = _capture_start_provenance(config, repo_root)
        self._thread: threading.Thread | None = None
        self._logger = logging.getLogger(f"bowlfeeder.ui.{run_id}")

    @property
    def is_live_camera(self) -> bool:
        return self.config.source.kind == "mindvision"

    def should_stop(self) -> bool:
        with self._ctrl_cond:
            return self._stop_requested

    def wait_if_paused(self) -> None:
        with self._ctrl_cond:
            while self._paused and self._step_allowance <= 0 and not self._stop_requested:
                self._ctrl_cond.wait()

    def on_step(
        self,
        frame: FramePacket,
        detections: Detections,
        step: TrackingStep,
        events: tuple[SensorEvent, ...],
        correlations: tuple[EventCorrelation, ...],
        counts: CountSnapshot,
    ) -> None:
        """Lightweight O(1) handoff; never encodes JPEG or writes network I/O."""
        record = StepRecord(
            run_id=self.run_id,
            sequence=frame.stamp.sequence,
            frame=frame,
            detections=detections,
            step=step,
            events=events,
            correlations=correlations,
            counts=counts,
        )
        self._buffer.append(record)
        with self._events_lock:
            self.frames_processed += 1
            self.last_counts = counts
            if len(self._events) + len(events) > self._max_events:
                self.event_limit_reached = True
                self.stop()
            else:
                self._events.extend(serialize_event(ev) for ev in events)
                self._correlations.extend(serialize_correlation(link) for link in correlations)

        with self._preview_cond:
            self._latest_preview = record
            self._preview_seq = record.sequence
            self._preview_cond.notify_all()

        with self._ctrl_cond:
            if self._paused and self._step_allowance > 0:
                self._step_allowance -= 1

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("RunSession can only be started once")
        self.status = "running"
        self._thread = threading.Thread(target=self._run_worker, daemon=True)
        self._thread.start()

    def _run_worker(self) -> None:
        start_ns = perf_counter_ns()
        try:
            pipe = self._factory(self.config, self.run_id, self._logger, self, self)
            summary = pipe.run()
            self.summary = summary
            self.last_counts = summary.counts
            self.frames_processed = summary.frames
            with self._ctrl_cond:
                stopped = self._stop_requested
            self.status = "stopped" if stopped else "completed"
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            self.status = "failed"
        finally:
            self.elapsed_s = (perf_counter_ns() - start_ns) / 1e9
            with self._preview_cond:
                self._preview_cond.notify_all()

    def pause(self) -> str:
        if self.is_live_camera:
            self._preview_paused = True
            return "preview_paused"
        with self._ctrl_cond:
            self._paused = True
            self._step_allowance = 0
            self._ctrl_cond.notify_all()
        if self.status == "running":
            self.status = "paused"
        return "paused"

    def resume(self) -> str:
        if self.is_live_camera:
            self._preview_paused = False
            return "running"
        with self._ctrl_cond:
            self._paused = False
            self._step_allowance = 0
            self._ctrl_cond.notify_all()
        if self.status == "paused":
            self.status = "running"
        return "running"

    def step_once(self) -> None:
        if self.is_live_camera:
            raise RuntimeError("Algorithm step is not supported on live camera; use Stop instead")
        with self._ctrl_cond:
            self._paused = True
            self._step_allowance += 1
            self._ctrl_cond.notify_all()
        if self.status == "running":
            self.status = "paused"

    def stop(self) -> None:
        with self._ctrl_cond:
            self._stop_requested = True
            self._paused = False
            self._ctrl_cond.notify_all()

    def wait_finished(self, timeout: float | None = None) -> bool:
        if self._thread is None:
            return True
        self._thread.join(timeout=timeout)
        return not self._thread.is_alive()

    def wait_next_preview(self, last_seq: int, timeout: float = 0.25) -> StepRecord | None:
        with self._preview_cond:
            if self._preview_paused:
                return None
            if self._preview_seq <= last_seq and self.status in ("created", "running", "paused"):
                self._preview_cond.wait(timeout=timeout)
            if self._preview_paused or self._preview_seq <= last_seq:
                return None
            return self._latest_preview

    def get_buffered_frame(self, sequence: int) -> StepRecord | None:
        return self._buffer.get(sequence)

    def get_latest_frame(self) -> StepRecord | None:
        return self._buffer.latest()

    def status_payload(self) -> dict[str, Any]:
        with self._events_lock:
            counts = {
                "ok": self.last_counts.ok,
                "ng": self.last_counts.ng,
                "unknown": self.last_counts.unknown,
                "total": self.last_counts.total,
            }
            event_count = len(self._events)
            corr_count = len(self._correlations)
            recent_events = list(self._events[-50:])
        return {
            "run_id": self.run_id,
            "mode": self.config.source.kind,
            "status": self.status,
            "preview_paused": self._preview_paused,
            "error": self.error,
            "event_limit_reached": self.event_limit_reached,
            "frames_processed": self.frames_processed,
            "counts": counts,
            "event_count": event_count,
            "correlation_count": corr_count,
            "recent_events": recent_events,
            "buffer": self._buffer.stats(),
            "elapsed_s": (self.summary.elapsed_s if self.summary is not None else self.elapsed_s),
            "processing_duration_s": (
                self.summary.processing_duration_s if self.summary is not None else None
            ),
        }

    def save_run(self, output_root: Path) -> Path:
        """Explicitly persist run artifacts to output/runs/<run_id>/ without overwriting."""
        run_dir = output_root / "runs" / self.run_id
        if run_dir.exists():
            raise FileExistsError(f"Run directory already exists: {run_dir}")
        run_dir.mkdir(parents=True, exist_ok=False)

        (run_dir / "config.yaml").write_text(self.config_yaml, encoding="utf-8")

        now_src = _file_fingerprint(getattr(self.config.source, "path", None))
        now_model = _file_fingerprint(
            self.config.vision.detector.model_path
            if self.config.vision.detector is not None
            else None
        )
        modified_since_start = {
            "source_file": now_src != self._start_provenance.get("source_file"),
            "model_file": now_model != self._start_provenance.get("model_file"),
        }

        with self._events_lock:
            events_copy = list(self._events)
            corrs_copy = list(self._correlations)
            counts_dict = {
                "ok": self.last_counts.ok,
                "ng": self.last_counts.ng,
                "unknown": self.last_counts.unknown,
                "total": self.last_counts.total,
            }

        summary_payload = {
            "run_id": self.run_id,
            "mode": self.config.source.kind,
            "status": self.status,
            "error": self.error,
            "event_limit_reached": self.event_limit_reached,
            "frames": self.frames_processed,
            "timeouts": self.summary.timeouts if self.summary is not None else None,
            "sequence_gaps": self.summary.sequence_gaps if self.summary is not None else None,
            "processing_duration_s": (
                self.summary.processing_duration_s if self.summary is not None else None
            ),
            "elapsed_s": self.summary.elapsed_s if self.summary is not None else self.elapsed_s,
            "counts": counts_dict,
            "provenance_at_start": self._start_provenance,
            "files_modified_since_run_start": modified_since_start,
            "effective_config": asdict(self.config),
        }
        (run_dir / "summary.json").write_text(
            json.dumps(summary_payload, indent=2, allow_nan=False), encoding="utf-8"
        )

        lines = [json.dumps({"kind": "event", **ev}) for ev in events_copy]
        lines.extend(json.dumps({"kind": "correlation", **corr}) for corr in corrs_copy)
        (run_dir / "events.jsonl").write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        return run_dir


class RunManager:
    """Coordinates a single active run and retains completed/failed runs for inspection/saving."""

    def __init__(
        self,
        *,
        pipeline_factory: PipelineFactory,
        output_root: Path,
        repo_root: Path | None = None,
    ) -> None:
        self._factory = pipeline_factory
        self._output_root = output_root
        self._repo_root = repo_root
        self._lock = threading.Lock()
        self._runs: dict[str, RunSession] = {}
        self._active_id: str | None = None

    def start_run(self, config: RunConfig, config_yaml: str) -> RunSession:
        with self._lock:
            if self._active_id is not None:
                active = self._runs[self._active_id]
                if active.status in ("created", "running", "paused"):
                    raise RuntimeError(f"Run {active.run_id} is still active; stop it first")
            run_id = str(uuid4())
            session = RunSession(
                run_id=run_id,
                config=config,
                config_yaml=config_yaml,
                pipeline_factory=self._factory,
                repo_root=self._repo_root,
            )
            self._runs[run_id] = session
            self._active_id = run_id
            session.start()
            return session

    def get(self, run_id: str) -> RunSession:
        with self._lock:
            if run_id not in self._runs:
                raise KeyError(f"Unknown run_id: {run_id}")
            return self._runs[run_id]

    def latest(self) -> RunSession | None:
        with self._lock:
            return self._runs.get(self._active_id) if self._active_id else None

    def shutdown(self) -> None:
        """Cooperative stop then join: Pipeline finally releases the SDK handle."""
        with self._lock:
            runs = list(self._runs.values())
        for run in runs:
            run.stop()
        for run in runs:
            if not run.wait_finished(timeout=10):
                raise RuntimeError("Acquisition did not stop within shutdown timeout")

    def save_run(self, run_id: str) -> Path:
        return self.get(run_id).save_run(self._output_root)


def parse_yaml_config_text(config_yaml: str, tmp_dir: Path) -> RunConfig:
    """Validate YAML text using the strict runtime loader without duplicating schema logic."""
    from bowlfeeder.application.runtime import load_config_text

    return load_config_text(config_yaml)


def dump_config_yaml(config_dict: dict[str, Any]) -> str:
    return yaml.safe_dump(config_dict, sort_keys=False)
