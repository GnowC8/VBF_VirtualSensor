"""Offline video file FrameSource with explicit PTS timestamp semantics."""

from pathlib import Path
from time import monotonic_ns

from bowlfeeder.core.models import (
    FrameGeometry,
    FramePacket,
    FrameRead,
    FrameStamp,
    PixelFormat,
    ReadStatus,
    TimestampBasis,
    require_name,
)


class VideoFileSource:
    """Reads BGR8 frames from an offline video file via OpenCV VideoCapture."""

    def __init__(
        self,
        run_id: str,
        session_id: str,
        path: Path,
        *,
        max_frames: int = 0,
        fallback_fps: float = 30.0,
    ) -> None:
        require_name(run_id, "run_id")
        require_name(session_id, "session_id")
        if type(max_frames) is not int or max_frames < 0:
            raise ValueError("max_frames must be a nonnegative integer")
        if not 0 < fallback_fps < float("inf"):
            raise ValueError("fallback_fps must be finite and positive")
        self._run_id = run_id
        self._session_id = session_id
        self._path = Path(path)
        self._max_frames = max_frames
        self._fallback_fps = float(fallback_fps)
        self._capture = None
        self._fps = self._fallback_fps
        self._sequence = 0
        self._last_time_s = 0.0
        self._source_id = f"video:{self._path.name}"

    def open(self) -> None:
        if self._capture is not None:
            raise RuntimeError("video source is already open")
        if not self._path.is_file():
            raise OSError(f"Video file not found: {self._path}")
        import cv2

        cap = cv2.VideoCapture(str(self._path))
        if not cap.isOpened():
            cap.release()
            raise OSError(f"Cannot open video file: {self._path}")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        self._fps = fps if 0 < fps < float("inf") else self._fallback_fps
        self._capture = cap
        self._sequence = 0
        self._last_time_s = 0.0

    def read(self) -> FrameRead:
        if self._capture is None:
            raise RuntimeError("video source is not open")
        if self._max_frames > 0 and self._sequence >= self._max_frames:
            return FrameRead(ReadStatus.END)
        import cv2
        import numpy as np

        pos_msec = float(self._capture.get(cv2.CAP_PROP_POS_MSEC) or 0.0)
        ok, frame = self._capture.read()
        if not ok or frame is None:
            return FrameRead(ReadStatus.END)
        acquired_ns = monotonic_ns()
        if frame.ndim == 2:
            height, width = frame.shape
            fmt = PixelFormat.MONO8
        elif frame.ndim == 3 and frame.shape[2] == 3:
            height, width, _ = frame.shape
            fmt = PixelFormat.BGR8
        else:
            raise ValueError(f"Unsupported video frame shape: {frame.shape}")
        contiguous = np.ascontiguousarray(frame, dtype=np.uint8)
        geometry = FrameGeometry(int(width), int(height), fmt)
        pts_s = pos_msec / 1000.0 if pos_msec > 0 else (self._sequence / self._fps)
        if self._sequence > 0 and pts_s < self._last_time_s:
            pts_s = max(self._last_time_s, self._sequence / self._fps)
        self._last_time_s = pts_s
        stamp = FrameStamp(
            self._run_id,
            self._session_id,
            self._source_id,
            self._sequence,
            pts_s,
            TimestampBasis.VIDEO_PTS,
            acquired_ns,
        )
        self._sequence += 1
        return FrameRead(ReadStatus.FRAME, FramePacket(stamp, geometry, contiguous.tobytes()))

    def close(self) -> None:
        cap = self._capture
        self._capture = None
        if cap is not None:
            cap.release()
