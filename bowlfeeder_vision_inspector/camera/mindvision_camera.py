import numpy as np

from bowlfeeder_vision_inspector.camera.camera_interface import CameraInterface
from bowlfeeder_vision_inspector.camera.vendor import mvsdk


class MindVisionCamera(CameraInterface):
    """HAL implementation for MindVision industrial cameras via the vendored mvsdk."""

    def __init__(self, device_index: int = 0) -> None:
        self._device_index = device_index
        self._handle = None

    def connect(self) -> bool:
        raise NotImplementedError

    def disconnect(self) -> None:
        raise NotImplementedError

    def is_connected(self) -> bool:
        return self._handle is not None

    def read_frame(self) -> np.ndarray | None:
        raise NotImplementedError

    def set_exposure(self, value: float | str) -> None:
        raise NotImplementedError

    def set_rotation(self, degrees: int) -> None:
        raise NotImplementedError
