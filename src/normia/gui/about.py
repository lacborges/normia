"""Version, licence and the software normia is made of."""

from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout

from normia.gui.theme import app_icon


def normia_version() -> str:
    try:
        return version("normia")
    except PackageNotFoundError:
        return "unknown"


def other_licences() -> str:
    """The installers contain this list; from the source code the packages have their own."""
    folder = Path(getattr(sys, "_MEIPASS", ""))
    path = folder / "THIRD_PARTY.txt"
    if getattr(sys, "frozen", False) and path.is_file():
        return path.read_text(encoding="utf-8")
    return "The licences are in the folders of the installed Python packages."


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About normia")
        self.resize(640, 480)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(64, 64))
        text = QLabel(
            f"<h3>normia {normia_version()}</h3>"
            "<p>Write standards paragraph by paragraph and follow their evolution.</p>"
            "<p>Free software under the GNU Affero General Public License, version 3. The source "
            "code is available from the people who gave you this program.</p>"
            "<p>normia contains the following software:</p>",
            wordWrap=True,
        )
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        others = QPlainTextEdit(other_licences(), readOnly=True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(logo)
        layout.addWidget(text)
        layout.addWidget(others, 1)
        layout.addWidget(buttons)
