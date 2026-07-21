import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from application.config_service import ConfigService
from ui.main_window import MainWindow


def main() -> int:
    config_service = ConfigService.instance(Path("config/settings.yaml"))
    app = QApplication(sys.argv)

    qss_path = Path(config_service.get("ui.qss_path"))
    if qss_path.is_file():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    window = MainWindow(config_service)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
