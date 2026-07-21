import queue
from typing import Any


class DropOldFrameQueue:
    """Bounded queue that discards the oldest item instead of blocking the producer."""

    def __init__(self, maxsize: int = 2) -> None:
        self._queue: queue.Queue = queue.Queue(maxsize=maxsize)

    def put(self, item: Any) -> None:
        if self._queue.full():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
        self._queue.put_nowait(item)

    def get(self, timeout: float | None = None) -> Any:
        return self._queue.get(timeout=timeout)

    def empty(self) -> bool:
        return self._queue.empty()
