from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class ControlPanel(QWidget):
    """Connect / Camera config / ROI config / Run-Stop / Record buttons. Enable/disable
    state is driven externally by gui/app_state.py's UiEnabledState."""

    connect_clicked = Signal()
    disconnect_clicked = Signal()
    camera_config_clicked = Signal()
    roi_config_clicked = Signal()
    run_clicked = Signal()
    stop_clicked = Signal()
    record_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.connect_button = QPushButton("Connect")
        self.camera_config_button = QPushButton("Camera Config")
        self.roi_config_button = QPushButton("Object Counting Config")
        self.run_stop_button = QPushButton("Run")
        self.record_button = QPushButton("Record")
        self.record_button.setCheckable(True)

        layout = QHBoxLayout(self)
        for button in (
            self.connect_button,
            self.camera_config_button,
            self.roi_config_button,
            self.run_stop_button,
            self.record_button,
        ):
            layout.addWidget(button)

        self.connect_button.clicked.connect(self._on_connect_clicked)
        self.camera_config_button.clicked.connect(self.camera_config_clicked)
        self.roi_config_button.clicked.connect(self.roi_config_clicked)
        self.run_stop_button.clicked.connect(self._on_run_stop_clicked)
        self.record_button.clicked.connect(self.record_clicked)

        self._connected = False
        self._running = False

    def _on_connect_clicked(self) -> None:
        if self._connected:
            self.disconnect_clicked.emit()
        else:
            self.connect_clicked.emit()

    def _on_run_stop_clicked(self) -> None:
        if self._running:
            self.stop_clicked.emit()
        else:
            self.run_clicked.emit()
