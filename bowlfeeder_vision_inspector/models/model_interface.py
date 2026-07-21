import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np


@dataclass
class InferenceResult:
    annotated_frame: np.ndarray
    count: int
    orientation_list: list[str] = field(default_factory=list)


class ModelInterface(ABC):
    """Contract between the inference worker and whatever counting/orientation model is used."""

    @abstractmethod
    def infer(self, frame: np.ndarray) -> InferenceResult:
        ...


class PlaceholderModel(ModelInterface):
    """Stand-in model that fabricates results so the UI pipeline can be exercised
    end-to-end before a real detector is wired in."""

    def __init__(self, orientation_classes: list[str]) -> None:
        self._orientation_classes = orientation_classes

    def infer(self, frame: np.ndarray) -> InferenceResult:
        count = random.randint(0, 3)
        orientation_list = [random.choice(self._orientation_classes) for _ in range(count)]
        return InferenceResult(annotated_frame=frame, count=count, orientation_list=orientation_list)
