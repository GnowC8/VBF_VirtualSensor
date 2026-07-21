import queue

import numpy as np
from PySide6.QtCore import QThread, Signal

from bowlfeeder_vision_inspector.core.queues import DropOldFrameQueue
from bowlfeeder_vision_inspector.models.model_interface import InferenceResult, ModelInterface


class InferenceWorker(QThread):
    """Consumes frames pushed onto a DropOldFrameQueue and runs the counting model.
    Only active while the algorithm is in the Run state."""

    result_ready = Signal(InferenceResult)

    def __init__(self, model: ModelInterface, frame_queue: DropOldFrameQueue) -> None:
        super().__init__()
        self._model = model
        self._frame_queue = frame_queue
        self._running = False

    def submit_frame(self, frame: np.ndarray) -> None:
        self._frame_queue.put(frame)

    def run(self) -> None:
        self._running = True
        while self._running:
            try:
                frame = self._frame_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            result = self._model.infer(frame)
            self.result_ready.emit(result)

    def stop(self) -> None:
        self._running = False
        self.wait()
