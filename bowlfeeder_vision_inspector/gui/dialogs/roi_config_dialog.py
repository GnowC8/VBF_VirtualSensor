from typing import Any

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from bowlfeeder_vision_inspector.gui.widgets.video_view import VideoView


class RoiConfigDialog(QDialog):
    """Overlay dialog for drawing the ROI polygon and line-cross on top of the current
    video frame, and picking which stats to display while running (design spec section
    3, step 3). Mouse-driven drawing is added later; this establishes the dialog shell
    and the Save/Lock -> config.yaml commit point."""

    def __init__(self, roi_config: dict[str, Any], frame, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Object Counting Config")
        self._roi_config = dict(roi_config)

        self.video_view = VideoView(self)
        if frame is not None:
            self.video_view.show_frame(frame)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.video_view)
        layout.addWidget(buttons)

    def result_config(self) -> dict[str, Any]:
        return self._roi_config
