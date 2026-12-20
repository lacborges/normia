from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from normia.core.settings import load_settings
from normia.gui.main_window import MainWindow
from normia.gui.selftest import run_self_test
from normia.gui.theme import app_icon, apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("normia")
    app.setDesktopFileName("normia")
    app.setWindowIcon(app_icon())
    apply_theme(load_settings().theme)
    arguments = app.arguments()[1:]
    if len(arguments) == 2 and arguments[0] == "--self-test":
        return run_self_test(Path(arguments[1]))
    window = MainWindow()
    window.show()
    if arguments:
        window.open_path(Path(arguments[0]))
    return app.exec()
