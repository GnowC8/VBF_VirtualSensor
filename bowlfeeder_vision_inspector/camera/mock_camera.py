import numpy as np

from bowlfeeder_vision_inspector.camera.camera_interface import CameraInterface


class MockCamera(CameraInterface):
    """Synthetic frame source used for tests and dev without hardware."""

    def __init__(self, resolution: tuple[int, int] = (1280, 720)) -> None:
        self._resolution = resolution
        self._connected = False

    def connect(self) -> bool:
        self._connected = True
        return True

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def read_frame(self) -> np.ndarray | None:
        if not self._connected:
            return None
        width, height = self._resolution
        return np.zeros((height, width, 3), dtype=np.uint8)

    def set_exposure(self, value: float | str) -> None:
        pass

    def set_rotation(self, degrees: int) -> None:
        pass
