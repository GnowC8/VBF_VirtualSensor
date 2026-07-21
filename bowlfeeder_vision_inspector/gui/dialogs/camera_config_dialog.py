from typing import Any

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QWidget


class CameraConfigDialog(QDialog):
    """Exposure / color / rotation controls with a live (non-recorded) preview.
    Only openable while Connected and the algorithm is Stopped (design spec section 3, step 2)."""

    def __init__(self, camera_config: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Camera Config")
        self._camera_config = dict(camera_config)

        layout = QFormLayout(self)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def result_config(self) -> dict[str, Any]:
        return self._camera_config
