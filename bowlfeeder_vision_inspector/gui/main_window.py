from typing import Any

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QVBoxLayout, QWidget

from bowlfeeder_vision_inspector.core.pipeline import Pipeline
from bowlfeeder_vision_inspector.gui.app_state import AppStateMachine, UiEnabledState
from bowlfeeder_vision_inspector.gui.dialogs.camera_config_dialog import CameraConfigDialog
from bowlfeeder_vision_inspector.gui.dialogs.roi_config_dialog import RoiConfigDialog
from bowlfeeder_vision_inspector.gui.widgets.control_panel import ControlPanel
from bowlfeeder_vision_inspector.gui.widgets.stats_panel import StatsPanel
from bowlfeeder_vision_inspector.gui.widgets.video_view import VideoView


class MainWindow(QMainWindow):
    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__()
        self.setWindowTitle("Bowl Feeder Virtual Sensor")

        self._config = config
        self._pipeline = Pipeline(config)
        self._state = AppStateMachine()
        self._last_frame = None

        self.video_view = VideoView()
        self.stats_panel = StatsPanel()
        self.control_panel = ControlPanel()

        central = QWidget()
        root_layout = QVBoxLayout(central)
        content_layout = QHBoxLayout()
        content_layout.addWidget(self.video_view, stretch=3)
        content_layout.addWidget(self.stats_panel, stretch=1)
        root_layout.addLayout(content_layout)
        root_layout.addWidget(self.control_panel)
        self.setCentralWidget(central)

        self._wire_signals()
        self._state.state_changed.connect(self._apply_ui_state)
        self._apply_ui_state(self._state.current_ui_state())

    def _wire_signals(self) -> None:
        self.control_panel.connect_clicked.connect(self._on_connect)
        self.control_panel.disconnect_clicked.connect(self._on_disconnect)
        self.control_panel.camera_config_clicked.connect(self._on_camera_config)
        self.control_panel.roi_config_clicked.connect(self._on_roi_config)
        self.control_panel.run_clicked.connect(self._on_run)
        self.control_panel.stop_clicked.connect(self._on_stop)
        self.control_panel.record_clicked.connect(self._on_record_toggle)

        self._pipeline.frame_ready.connect(self._on_frame_ready)
        self._pipeline.inference_result_ready.connect(self.stats_panel.update_result)
        self._pipeline.connection_lost.connect(self._on_connection_lost)

    def _on_connect(self) -> None:
        if self._pipeline.connect():
            self._state.on_connected()
        else:
            QMessageBox.warning(self, "Connect", "Could not connect to camera.")

    def _on_disconnect(self) -> None:
        self._pipeline.disconnect()
        self._state.on_disconnected()

    def _on_connection_lost(self) -> None:
        self._pipeline.disconnect()
        self._state.on_connection_lost()
        QMessageBox.critical(self, "Connection lost", "Camera connection was lost. Please reconnect.")

    def _on_camera_config(self) -> None:
        dialog = CameraConfigDialog(self._config["camera"], self)
        if dialog.exec():
            self._config["camera"] = dialog.result_config()

    def _on_roi_config(self) -> None:
        dialog = RoiConfigDialog(self._config["roi"], self._last_frame, self)
        if dialog.exec():
            self._config["roi"] = dialog.result_config()
            self._config["roi"]["locked"] = True
            self._state.on_roi_locked()

    def _on_run(self) -> None:
        self._pipeline.start_run()
        self._state.on_run()

    def _on_stop(self) -> None:
        self._pipeline.stop_run()
        self._state.on_stop()

    def _on_record_toggle(self) -> None:
        if self.control_panel.record_button.isChecked():
            self._pipeline.start_record()
        else:
            self._pipeline.stop_record()

    def _on_frame_ready(self, frame) -> None:
        self._last_frame = frame
        self.video_view.show_frame(frame)

    def _apply_ui_state(self, ui_state: UiEnabledState) -> None:
        self.control_panel.connect_button.setEnabled(
            ui_state.connect_button_enabled or ui_state.disconnect_button_enabled
        )
        self.control_panel.connect_button.setText("Disconnect" if ui_state.disconnect_button_enabled else "Connect")
        self.control_panel.camera_config_button.setEnabled(ui_state.camera_config_enabled)
        self.control_panel.roi_config_button.setEnabled(ui_state.roi_config_enabled)
        self.control_panel.run_stop_button.setEnabled(ui_state.run_button_enabled)
        self.control_panel.run_stop_button.setText("Stop" if ui_state.run_button_is_stop else "Run")
        self.control_panel.record_button.setEnabled(ui_state.record_button_enabled)
