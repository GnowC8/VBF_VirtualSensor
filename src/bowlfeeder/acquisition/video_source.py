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
        # Decide one timing basis per session; never switch bases mid-run.
        ok_first, _ = cap.read()
        first_pts = float(cap.get(cv2.CAP_PROP_POS_MSEC))
        ok_second, _ = cap.read()
        second_pts = float(cap.get(cv2.CAP_PROP_POS_MSEC))
        self._timestamp_basis = (
            TimestampBasis.VIDEO_PTS
            if ok_first and ok_second and 0 <= first_pts < second_pts < float("inf")
            else TimestampBasis.VIDEO_FPS_ESTIMATED
        )
        if not cap.set(cv2.CAP_PROP_POS_FRAMES, 0):
            cap.release()
            raise OSError("Decoder cannot reset after timestamp inspection")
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

        ok, frame = self._capture.read()
        if not ok or frame is None:
            return FrameRead(ReadStatus.END)
        pos_msec = float(self._capture.get(cv2.CAP_PROP_POS_MSEC))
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
        pts_s = (
            pos_msec / 1000.0
            if self._timestamp_basis == TimestampBasis.VIDEO_PTS
            else self._sequence / self._fps
        )
        if not 0 <= pts_s < float("inf") or (self._sequence > 0 and pts_s < self._last_time_s):
            raise ValueError("Decoder returned invalid/backward PTS; timestamp not fabricated")
        self._last_time_s = pts_s
        stamp = FrameStamp(
            self._run_id,
            self._session_id,
            self._source_id,
            self._sequence,
            pts_s,
            self._timestamp_basis,
            acquired_ns,
        )
        self._sequence += 1
        return FrameRead(ReadStatus.FRAME, FramePacket(stamp, geometry, contiguous.tobytes()))

    def metadata(self):
        import cv2

        count = int(self._capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = float(self._capture.get(cv2.CAP_PROP_FPS))
        return {
            "file_name": self._path.name,
            "source_path": str(self._path.resolve()),
            "file_size": self._path.stat().st_size,
            "width": int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            "source_fps": fps if fps > 0 else None,
            "total_frames": count if count > 0 else None,
            "duration_s": count / fps if count > 0 and fps > 0 else None,
            "decoder": self._capture.getBackendName(),
            "timestamp": self._timestamp_basis.value,
            "estimated_fps_basis": self._fps
            if self._timestamp_basis == TimestampBasis.VIDEO_FPS_ESTIMATED
            else None,
        }

    def seek(self, index):
        import cv2

        if type(index) is not int or index < 0:
            raise ValueError("Frame index must be nonnegative")
        count = self.metadata()["total_frames"]
        if count and index >= count:
            raise ValueError("Frame index beyond video end")
        if not self._capture.set(cv2.CAP_PROP_POS_FRAMES, index):
            raise RuntimeError("Decoder does not support seeking")
        self._sequence = index
        self._last_time_s = 0

    def close(self) -> None:
        cap = self._capture
        self._capture = None
        if cap is not None:
            cap.release()


class VideoRecorder:
    """Bounded asynchronous MJPEG recorder; timestamps preserve acquisition timing."""

    def __init__(self, path, fps, geometry):
        import json
        import queue
        import threading

        import cv2

        self.path, self.fps, self.geometry = Path(path), fps, geometry
        self.queue = queue.Queue(maxsize=8)
        self.accept_lock = threading.Lock()
        self.record_metadata = {}
        self.first_frame_ns = self.last_frame_ns = None
        self.closing = threading.Event()
        self.written = self.dropped = 0
        self.error = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive reservations: never overwrite an existing file or sidecar.
        paths = [
            self.path,
            self.path.with_suffix(".timestamps.jsonl"),
            self.path.with_suffix(".manifest.json"),
        ]
        handles = []
        try:
            for target in paths:
                handles.append(target.open("xb"))
        except BaseException:
            for target, handle in zip(paths, handles):
                handle.close()
                target.unlink(missing_ok=True)
            raise
        handles[0].close()
        self.times, self.manifest = handles[1:]
        self.writer = cv2.VideoWriter(
            str(self.path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (geometry.width, geometry.height)
        )
        if not self.writer.isOpened():
            self.writer.release()
            self.times.close()
            self.manifest.close()
            for target in paths:
                target.unlink(missing_ok=True)
            raise OSError("MJPEG video encoder could not open the destination")

        def work():
            import numpy as np

            try:
                while not self.closing.is_set() or not self.queue.empty():
                    try:
                        frame = self.queue.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if frame.geometry != geometry:
                        raise ValueError("Frame geometry changed during recording")
                    g = frame.geometry
                    image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
                    if image.shape[2] == 1:
                        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
                    self.writer.write(image)
                    self.times.write(
                        (
                            json.dumps(
                                dict(
                                    frame_id=frame.stamp.sequence,
                                    source_time_s=frame.stamp.source_time_s,
                                    acquired_monotonic_ns=frame.stamp.acquired_monotonic_ns,
                                    timestamp_basis=frame.stamp.timestamp_basis.value,
                                )
                            )
                            + "\n"
                        ).encode()
                    )
                    if self.first_frame_ns is None:
                        self.first_frame_ns = frame.stamp.acquired_monotonic_ns
                    self.last_frame_ns = frame.stamp.acquired_monotonic_ns
                    self.written += 1
            except Exception as exc:
                self.error = str(exc)
                self.closing.set()
            finally:
                self.writer.release()
                result = dict(
                    path=str(self.path),
                    codec="MJPG",
                    container="AVI",
                    nominal_fps=fps,
                    width=geometry.width,
                    height=geometry.height,
                    image_transforms=geometry.transforms,
                    written=self.written,
                    dropped=self.dropped,
                    error=self.error,
                    timing="constant-FPS AVI; actual frame times in timestamps.jsonl",
                )
                result.update(self.record_metadata)
                result.update(
                    first_frame_monotonic_ns=self.first_frame_ns,
                    last_frame_monotonic_ns=self.last_frame_ns,
                )
                self.manifest.write(json.dumps(result, indent=2).encode())
                self.times.close()
                self.manifest.close()

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def accept(self, frame):
        import queue

        with self.accept_lock:
            if self.closing.is_set():
                return
            try:
                self.queue.put_nowait(frame)
            except queue.Full:
                self.dropped += 1

    def close(self):
        with self.accept_lock:
            self.closing.set()
        self.thread.join(15)
        if self.thread.is_alive():
            raise RuntimeError("Recording encoder is still finalizing")

    def status(self):
        return dict(
            active=not self.closing.is_set(),
            path=str(self.path),
            written=self.written,
            dropped=self.dropped,
            error=self.error,
            nominal_fps=self.fps,
        )
