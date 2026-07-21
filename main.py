import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from bowlfeeder_vision_inspector.gui.main_window import MainWindow
from bowlfeeder_vision_inspector.utils.config_loader import load_config


def main() -> int:
    config = load_config(Path("config.yaml"))
    app = QApplication(sys.argv)
    window = MainWindow(config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
``