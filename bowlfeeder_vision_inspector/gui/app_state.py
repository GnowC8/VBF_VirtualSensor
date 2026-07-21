from dataclasses import dataclass
from enum import Enum, auto

from PySide6.QtCore import QObject, Signal


class ConnectionState(Enum):
    DISCONNECTED = auto()
    CONNECTED = auto()


class RunState(Enum):
    STOPPED = auto()
    RUNNING = auto()


@dataclass(frozen=True)
class UiEnabledState:
    """What the GUI should enable/disable, per the state matrix in the design spec (section 6)."""

    connect_button_enabled: bool
    disconnect_button_enabled: bool
    camera_config_enabled: bool
    roi_config_enabled: bool
    run_button_enabled: bool
    run_button_is_stop: bool
    record_button_enabled: bool
    show_live_video: bool
    show_roi_overlay: bool


class AppStateMachine(QObject):
    """Tracks the three independent control axes (Connect, Record, Run) plus whether
    ROI/line-cross has been locked, and derives UI enable/disable state from them.
    Mirrors design_spec_virtual_sensor.md sections 4 and 6."""

    state_changed = Signal(UiEnabledState)

    def __init__(self) -> None:
        super().__init__()
        self._connection = ConnectionState.DISCONNECTED
        self._run = RunState.STOPPED
        self._recording = False
        self._roi_locked = False
        self._connection_lost = False

    def on_connected(self) -> None:
        self._connection = ConnectionState.CONNECTED
        self._connection_lost = False
        self._emit()

    def on_disconnected(self) -> None:
        self._connection = ConnectionState.DISCONNECTED
        self._run = RunState.STOPPED
        self._recording = False
        self._emit()

    def on_connection_lost(self) -> None:
        self._connection_lost = True
        self._run = RunState.STOPPED
        self._recording = False
        self._emit()

    def on_roi_locked(self) -> None:
        self._roi_locked = True
        self._emit()

    def on_run(self) -> None:
        if self._connection == ConnectionState.CONNECTED and self._roi_locked:
            self._run = RunState.RUNNING
            self._emit()

    def on_stop(self) -> None:
        self._run = RunState.STOPPED
        self._emit()

    def on_record_start(self) -> None:
        if self._connection == ConnectionState.CONNECTED:
            self._recording = True
            self._emit()

    def on_record_stop(self) -> None:
        self._recording = False
        self._emit()

    def current_ui_state(self) -> UiEnabledState:
        connected = self._connection == ConnectionState.CONNECTED and not self._connection_lost
        running = self._run == RunState.RUNNING
        return UiEnabledState(
            connect_button_enabled=not connected,
            disconnect_button_enabled=connected,
            camera_config_enabled=connected and not running,
            roi_config_enabled=connected and not running,
            run_button_enabled=connected and self._roi_locked,
            run_button_is_stop=running,
            record_button_enabled=connected,
            show_live_video=connected,
            show_roi_overlay=running,
        )

    def _emit(self) -> None:
        self.state_changed.emit(self.current_ui_state())
