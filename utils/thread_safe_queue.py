"""Bounded, thread-safe frame/result queue with optional drop-oldest behavior.

Sizes and drop behavior come from config: pipeline.frame_queue_size /
result_queue_size / drop_frames_when_full — used to bound memory/latency
between capture, inference, and UI threads.

TODO: implement (likely a thin wrapper around queue.Queue with a
put-and-drop-oldest-on-full helper).
"""
from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class ThreadSafeQueue(Generic[T]):
    def __init__(self, maxsize: int, drop_when_full: bool) -> None:
        self._maxsize = maxsize
        self._drop_when_full = drop_when_full

    def put(self, item: T) -> None:
        raise NotImplementedError("TODO: implement bounded put with drop-oldest option")

    def get(self, timeout: float | None = None) -> T:
        raise NotImplementedError("TODO: implement blocking get with timeout")
