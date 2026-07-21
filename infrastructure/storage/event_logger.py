"""Append-only CSV event log: timestamp, id, class, orientation, confidence.

Path from config: logging.event_log_path. Used both by the live app and by
tools/run_pipeline_offline.py for offline accuracy evaluation.

TODO: implement CSV writing (stdlib csv module is sufficient).
"""
from __future__ import annotations

from pathlib import Path

from core.pipeline_result import CountEvent


class EventLogger:
    def __init__(self, log_path: Path) -> None:
        self._log_path = log_path

    def open(self) -> None:
        raise NotImplementedError("TODO: open CSV file, write header if new")

    def close(self) -> None:
        raise NotImplementedError("TODO: flush and close CSV file")

    def log_event(self, event: CountEvent) -> None:
        raise NotImplementedError("TODO: append one CSV row per event")
