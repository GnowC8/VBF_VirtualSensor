import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from bowlfeeder_vision_inspector.camera.camera_interface import CameraInterface


class CaptureWorker(QThread):
    """Continuously pulls frames from a CameraInterface. Runs from Connect until Disconnect,
    independent of the Run/Stop and Record axes."""

    frame_captured = Signal(np.ndarray)
    connection_lost = Signal()

    def __init__(self, camera: CameraInterface, poll_interval_s: float = 0.0) -> None:
        super().__init__()
        self._camera = camera
        self._poll_interval_s = poll_interval_s
        self._running = False

    def run(self) -> None:
        self._running = True
        while self._running:
            if not self._camera.is_connected():
                self.connection_lost.emit()
                break
            frame = self._camera.read_frame()
            if frame is None:
                self.connection_lost.emit()
                break
            self.frame_captured.emit(frame)
            if self._poll_interval_s:
                time.sleep(self._poll_interval_s)

    def stop(self) -> None:
        self._running = False
        self.wait()
