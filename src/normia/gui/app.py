from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from normia.core.settings import load_settings
from normia.gui.main_window import MainWindow
from normia.gui.theme import app_icon, apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("normia")
    app.setDesktopFileName("normia")
    app.setWindowIcon(app_icon())
    apply_theme(load_settings().theme)
    window = MainWindow()
    window.show()
    arguments = app.arguments()[1:]
    if arguments:
        window.open_path(Path(arguments[0]))
    return app.exec()
