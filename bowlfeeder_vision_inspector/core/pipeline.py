from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from bowlfeeder_vision_inspector.camera.camera_factory import create_camera
from bowlfeeder_vision_inspector.camera.camera_interface import CameraInterface
from bowlfeeder_vision_inspector.core.capture_worker import CaptureWorker
from bowlfeeder_vision_inspector.core.inference_worker import InferenceWorker
from bowlfeeder_vision_inspector.core.queues import DropOldFrameQueue
from bowlfeeder_vision_inspector.core.record_worker import RecordWorker
from bowlfeeder_vision_inspector.models.model_interface import InferenceResult, PlaceholderModel


class Pipeline(QObject):
    """Owns the camera and the three independent worker threads (capture, inference,
    record) and exposes the three control axes described in the design spec: Connect,
    Record, Run. Enable/disable policy for the axes lives in gui/app_state.py, not here."""

    frame_ready = Signal(object)
    inference_result_ready = Signal(InferenceResult)
    connection_lost = Signal()

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__()
        self._config = config
        self._camera: CameraInterface | None = None
        self._capture_worker: CaptureWorker | None = None
        self._inference_worker: InferenceWorker | None = None
        self._record_worker: RecordWorker | None = None

    def connect(self) -> bool:
        self._camera = create_camera(self._config["camera"])
        if not self._camera.connect():
            return False
        fps_target = self._config["camera"]["fps_target"]
        self._capture_worker = CaptureWorker(self._camera, poll_interval_s=1.0 / fps_target)
        self._capture_worker.frame_captured.connect(self._on_frame_captured)
        self._capture_worker.connection_lost.connect(self._on_connection_lost)
        self._capture_worker.start()
        return True

    def disconnect(self) -> None:
        if self._capture_worker is not None:
            self._capture_worker.stop()
            self._capture_worker = None
        if self._record_worker is not None:
            self.stop_record()
        if self._inference_worker is not None:
            self.stop_run()
        if self._camera is not None:
            self._camera.disconnect()
            self._camera = None

    def start_run(self) -> None:
        inference_cfg = self._config["inference"]
        model = PlaceholderModel(inference_cfg["orientation_classes"])
        frame_queue = DropOldFrameQueue(maxsize=self._config["pipeline"]["queue_maxsize"])
        self._inference_worker = InferenceWorker(model, frame_queue)
        self._inference_worker.result_ready.connect(self.inference_result_ready)
        self._inference_worker.start()

    def stop_run(self) -> None:
        if self._inference_worker is not None:
            self._inference_worker.stop()
            self._inference_worker = None

    def start_record(self) -> None:
        camera_cfg = self._config["camera"]
        recording_cfg = self._config["recording"]
        self._record_worker = RecordWorker(
            output_dir=Path(recording_cfg["output_dir"]),
            fps=camera_cfg["fps_target"],
            resolution=tuple(camera_cfg["resolution"]),
        )
        self._record_worker.start()

    def stop_record(self) -> None:
        if self._record_worker is not None:
            self._record_worker.stop()
            self._record_worker = None

    def _on_frame_captured(self, frame) -> None:
        self.frame_ready.emit(frame)
        if self._inference_worker is not None:
            self._inference_worker.submit_frame(frame)
        if self._record_worker is not None:
            self._record_worker.submit_frame(frame)

    def _on_connection_lost(self) -> None:
        self.stop_run()
        self.connection_lost.emit()
