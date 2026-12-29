"""Where the texts and comment tables of the document came from."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from normia.core.importing.source import all_sources, details, find_file
from normia.core.models import Source, Standard


class SourcesDialog(QDialog):
    def __init__(self, standard: Standard, folder: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sources of this document")
        self.resize(980, 600)
        self._folder = folder
        self._rows = all_sources(standard)
        hint = QLabel(
            "The files this document was imported from. Only their names are kept, not their "
            "folders: the fingerprint finds a file again, even renamed.",
            wordWrap=True,
        )
        hint.setProperty("soft", True)
        self.list = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.list.setHeaderLabels(["Part", "File", "Kind", "Last saved", "Imported"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for part, source in self._rows:
            values = (
                [source.file, source.kind, source.saved, source.imported]
                if source
                else ["not recorded", "", "", ""]
            )
            self.list.addTopLevelItem(QTreeWidgetItem([part, *values]))
        self.list.currentItemChanged.connect(lambda *_: self._show())
        self.details = QPlainTextEdit(readOnly=True)
        self.find_button = QPushButton("Find the file in a folder…")
        self.find_button.clicked.connect(lambda: self.find())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.addButton(self.find_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(self.list)
        splitter.addWidget(self.details)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(splitter, 1)
        layout.addWidget(buttons)
        self.list.setCurrentItem(self.list.topLevelItem(0))

    def current(self) -> Source | None:
        index = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self._rows[index][1] if 0 <= index < len(self._rows) else None

    def _show(self) -> None:
        source = self.current()
        self.find_button.setEnabled(bool(source and source.sha256))
        if source is None:
            self.details.setPlainText(
                "This part was not imported from a file, or it was imported before normia "
                "recorded the sources. Import it again to record its source."
            )
            return
        self.details.setPlainText("\n".join(f"{name}: {value}" for name, value in details(source)))

    def find(self, folder: Path | None = None) -> list[Path]:
        source = self.current()
        if source is None:
            return []
        if folder is None:
            chosen = QFileDialog.getExistingDirectory(self, "Search in which folder?", self._folder)
            if not chosen:
                return []
            folder = Path(chosen)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = find_file(source, folder)
        finally:
            QApplication.restoreOverrideCursor()
        if found:
            text = "This is the imported file:\n\n" + "\n".join(str(path) for path in found)
        else:
            text = f"No file in {folder} or its subfolders is exactly “{source.file}”."
        QMessageBox.information(self, "Find the file", text)
        return found
