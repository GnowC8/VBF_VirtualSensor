import queue
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal


class RecordWorker(QThread):
    """Writes frames to a video file on its own thread. Independent of Connect/Run —
    can be started or stopped at any time while the camera is connected."""

    recording_failed = Signal(str)

    def __init__(self, output_dir: Path, fps: float, resolution: tuple[int, int]) -> None:
        super().__init__()
        self._output_dir = Path(output_dir)
        self._fps = fps
        self._resolution = resolution
        self._frame_queue: queue.Queue = queue.Queue()
        self._recording = False

    def submit_frame(self, frame: np.ndarray) -> None:
        if self._recording:
            self._frame_queue.put(frame)

    def run(self) -> None:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self._output_dir / "recording.avi"
        fourcc = cv2.VideoWriter_fourcc(*"XVID")
        writer = cv2.VideoWriter(str(output_path), fourcc, self._fps, self._resolution)
        self._recording = True
        try:
            while self._recording:
                try:
                    frame = self._frame_queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                writer.write(frame)
        finally:
            writer.release()

    def stop(self) -> None:
        self._recording = False
        self.wait()
