from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from normia.gui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("normia")
    window = MainWindow()
    window.show()
    arguments = app.arguments()[1:]
    if arguments:
        window.open_path(Path(arguments[0]))
    return app.exec()
