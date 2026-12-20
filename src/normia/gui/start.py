"""Start page: what one can do first."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from normia.gui.theme import app_icon, icon


class StartPage(QWidget):
    new_requested = Signal()
    open_requested = Signal()
    import_requested = Signal()
    file_requested = Signal(object)  # Path

    def __init__(self, parent=None):
        super().__init__(parent)
        self._logo = QLabel()
        title = QLabel("normia")
        font = title.font()
        font.setPointSizeF(font.pointSizeF() * 2.4)
        font.setBold(True)
        title.setFont(font)
        subtitle = QLabel("Write standards paragraph by paragraph and follow their evolution")
        subtitle.setProperty("soft", True)
        names = QVBoxLayout()
        names.addWidget(title)
        names.addWidget(subtitle)
        head = QHBoxLayout()
        head.addWidget(self._logo)
        head.addLayout(names, 1)

        self.import_button = self._card(
            "Import\nDrafts (Word) and comment tables (Word, PDF), as many as you have",
            self.import_requested,
        )
        self.open_button = self._card("Open\nA normia document", self.open_requested)
        self.new_button = self._card("New\nAn empty standard", self.new_requested)
        hint = QLabel("You can also drop files on this window.")
        hint.setProperty("soft", True)
        self._recent_title = QLabel("Recent documents")
        self.recent = QVBoxLayout()
        self.recent.setSpacing(0)

        middle = QWidget()
        middle.setMaximumWidth(640)
        column = QVBoxLayout(middle)
        column.setSpacing(10)
        column.addStretch(1)
        column.addLayout(head)
        column.addSpacing(16)
        for widget in (self.import_button, self.open_button, self.new_button, hint):
            column.addWidget(widget)
        column.addSpacing(16)
        column.addWidget(self._recent_title)
        column.addLayout(self.recent)
        column.addStretch(2)
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        outer.addWidget(middle, 10)
        outer.addStretch(1)
        self.refresh_icons()

    def _card(self, text: str, signal) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("card", True)
        button.setIconSize(QSize(32, 32))
        button.clicked.connect(lambda: signal.emit())
        return button

    def refresh_icons(self) -> None:
        self._logo.setPixmap(app_icon().pixmap(64, 64))
        for button, name in (
            (self.import_button, "import"),
            (self.open_button, "open"),
            (self.new_button, "new"),
        ):
            button.setIcon(icon(name))

    def show_recent(self, names: list[str]) -> None:
        while self.recent.count():
            old = self.recent.takeAt(0).widget()
            old.hide()  # it is deleted a moment later only
            old.deleteLater()
        # Files that were moved or deleted are not offered.
        paths = [path for path in map(Path, names) if path.is_file()]
        self._recent_title.setVisible(bool(paths))
        for path in paths[:8]:
            button = QPushButton(f"{path.name}    {path.parent}")
            button.setProperty("link", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, p=path: self.file_requested.emit(p))
            self.recent.addWidget(button)
