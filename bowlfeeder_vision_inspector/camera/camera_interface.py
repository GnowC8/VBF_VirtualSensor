from abc import ABC, abstractmethod

import numpy as np


class CameraInterface(ABC):
    """Hardware abstraction for a frame source (real camera, video file, mock)."""

    @abstractmethod
    def connect(self) -> bool:
        """Open the device. Returns True on success."""

    @abstractmethod
    def disconnect(self) -> None:
        """Release the device."""

    @abstractmethod
    def is_connected(self) -> bool:
        ...

    @abstractmethod
    def read_frame(self) -> np.ndarray | None:
        """Return the latest frame (BGR), or None if unavailable."""

    @abstractmethod
    def set_exposure(self, value: float | str) -> None:
        ...

    @abstractmethod
    def set_rotation(self, degrees: int) -> None:
        ...
