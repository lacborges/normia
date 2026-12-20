"""What the user should look at after an import."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

from normia.core.importing.draft import CHECK_TAG, Remark


class ImportReport(QDialog):
    """Stays open beside the main window, so that the points can be gone through one by one."""

    node_requested = Signal(object)  # UUID

    def __init__(self, name: str, remarks: list[Remark], parent=None, text: str = ""):
        super().__init__(parent)
        self.setWindowTitle(f"Import of {name}")
        self.resize(560, 420)
        explanation = QLabel(
            text
            or "Click a point to go to its paragraph. These paragraphs have the tag "
            f"“{CHECK_TAG}”: search for it to find them later, and remove it when settled."
            if remarks
            else "Everything was imported."
        )
        explanation.setWordWrap(True)
        self.list = QListWidget(wordWrap=True)
        for remark in remarks:
            item = QListWidgetItem(remark.message)
            self.list.addItem(item)
        self._remarks = remarks
        # Not on every change of row: the list selects its first row by itself when shown.
        self.list.itemClicked.connect(lambda item: self._go(self.list.row(item)))
        self.list.itemActivated.connect(lambda item: self._go(self.list.row(item)))
        layout = QVBoxLayout(self)
        layout.addWidget(explanation)
        layout.addWidget(self.list)

    def _go(self, row: int) -> None:
        if 0 <= row < len(self._remarks) and self._remarks[row].node_id is not None:
            self.node_requested.emit(self._remarks[row].node_id)
