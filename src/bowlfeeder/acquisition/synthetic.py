"""Finite source for smoke tests, not scientific observations."""

from time import monotonic_ns

from bowlfeeder.core.models import (
    FrameGeometry,
    FramePacket,
    FrameRead,
    FrameStamp,
    ReadStatus,
    TimestampBasis,
    require_name,
)


class SyntheticSource:
    def __init__(
        self,
        run_id: str,
        session_id: str,
        geometry: FrameGeometry,
        frames: int,
        fps: float,
    ) -> None:
        require_name(run_id, "run_id")
        require_name(session_id, "session_id")
        if type(frames) is not int or frames <= 0 or not 0 < fps < float("inf"):
            raise ValueError("integer frame count and finite FPS must be positive")
        self._run_id = run_id
        self._session_id = session_id
        self._geometry = geometry
        self._frames = frames
        self._fps = fps
        self._index = 0
        self._opened = False

    def open(self) -> None:
        if self._opened:
            raise RuntimeError("source is already open")
        self._index = 0
        self._opened = True

    def read(self) -> FrameRead:
        if not self._opened:
            raise RuntimeError("source is not open")
        if self._index >= self._frames:
            return FrameRead(ReadStatus.END)
        index = self._index
        self._index += 1
        stamp = FrameStamp(
            self._run_id,
            self._session_id,
            "synthetic",
            index,
            index / self._fps,
            TimestampBasis.SYNTHETIC,
            monotonic_ns(),
        )
        pixels = bytes([index % 256]) * self._geometry.byte_count
        return FrameRead(ReadStatus.FRAME, FramePacket(stamp, self._geometry, pixels))

    def close(self) -> None:
        self._opened = False
