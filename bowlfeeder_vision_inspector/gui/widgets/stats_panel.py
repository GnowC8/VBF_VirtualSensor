from PySide6.QtWidgets import QFormLayout, QLabel, QWidget

from bowlfeeder_vision_inspector.models.model_interface import InferenceResult


class StatsPanel(QWidget):
    """Shows the configurable runtime overlays (FPS, count, orientation, ...) selected
    in the ROI config dialog (design spec section 3, step 3)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.fps_label = QLabel("-")
        self.count_label = QLabel("0")
        self.orientation_label = QLabel("-")

        layout = QFormLayout(self)
        layout.addRow("FPS", self.fps_label)
        layout.addRow("Count", self.count_label)
        layout.addRow("Orientation", self.orientation_label)

    def update_result(self, result: InferenceResult) -> None:
        self.count_label.setText(str(result.count))
        self.orientation_label.setText(", ".join(result.orientation_list) or "-")

    def update_fps(self, fps: float) -> None:
        self.fps_label.setText(f"{fps:.1f}")
