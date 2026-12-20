"""Import several files in one step."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from normia.core.importing.batch import WordSource, inspect
from normia.core.importing.comments import is_pdf
from normia.core.importing.word import Changes, ImportFailed

FILTER = "Drafts and comment tables (*.docx *.pdf)"


class ImportDialog(QDialog):
    def __init__(self, folder: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import drafts and comments")
        self.resize(980, 460)
        self._folder = folder
        self.sources: list[WordSource] = []

        explanation = QLabel(
            "Add all the files of one standard: its drafts and the tables with the comments on "
            "them. Comment tables can also be PDF files. normia recognises what each file is, puts "
            "the drafts in order, and finds the draft each table is about. Short names "
            "make the versions easier to read.",
            wordWrap=True,
        )
        add = QPushButton("Add files…")
        add.clicked.connect(lambda: self._browse())
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(lambda: self._remove())
        buttons = QHBoxLayout()
        buttons.addWidget(add)
        buttons.addWidget(self.remove_button)
        buttons.addStretch()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Last saved", "What it is", "Name", "Tracked changes", "File"]
        )
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(2, 230)
        self.message = QLabel(wordWrap=True)
        standard = QDialogButtonBox.StandardButton
        box = QDialogButtonBox(standard.Ok | standard.Cancel)
        self.ok = box.button(standard.Ok)
        self.ok.setText("Import")
        self.ok.setProperty("main", True)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(explanation)
        layout.addLayout(buttons)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.message)
        layout.addWidget(box)
        self._fill()

    def _browse(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "Add files", self._folder, FILTER)
        self.add([Path(name) for name in names])

    def add(self, paths: list[Path]) -> None:
        problems = []
        known = {source.path.resolve() for source in self.sources}
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for path in paths:
                if path.resolve() in known:
                    continue
                try:
                    self.sources.append(inspect(path))
                    known.add(path.resolve())
                except (OSError, ImportFailed) as error:
                    problems.append(f"{path.name}: {error}")
        finally:
            QApplication.restoreOverrideCursor()
        if paths:
            self._folder = str(paths[0].parent)
        self._fill(problems)

    def _remove(self) -> None:
        chosen = {index.row() for index in self.table.selectedIndexes()}
        self.sources = [s for i, s in enumerate(self.sources) if i not in chosen]
        self._fill()

    def _fill(self, problems: list[str] | None = None) -> None:
        self.sources.sort(key=lambda s: (s.is_comments, s.saved))
        self.table.setRowCount(len(self.sources))
        for row, source in enumerate(self.sources):
            for column, text in ((0, source.saved), (4, source.path.name)):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setToolTip(str(source.path))
                self.table.setItem(row, column, item)
            kind = QComboBox()
            kind.addItems(["Version of the text", "Comment table"])
            kind.setCurrentIndex(source.is_comments)
            kind.setEnabled(not is_pdf(source.path))
            kind.activated.connect(lambda index, s=source: self._set_kind(s, bool(index)))
            self.table.setCellWidget(row, 1, kind)
            name = QLineEdit(source.name)
            name.setCursorPosition(0)
            name.textEdited.connect(lambda text, s=source: setattr(s, "name", text))
            self.table.setCellWidget(row, 2, name)
            if source.is_comments or not source.tracked_changes:
                self.table.removeCellWidget(row, 3)
                item = QTableWidgetItem("" if source.is_comments else "none")
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, 3, item)
            else:
                changes = QComboBox()
                changes.addItem("Text before them", Changes.ORIGINAL)
                changes.addItem("Text with them", Changes.ACCEPTED)
                changes.setCurrentIndex(changes.findData(source.changes))
                changes.activated.connect(
                    lambda _, s=source, box=changes: setattr(s, "changes", box.currentData())
                )
                self.table.setCellWidget(row, 3, changes)
        for column in (0, 1, 3):
            self.table.resizeColumnToContents(column)
        versions = sum(not source.is_comments for source in self.sources)
        tables = len(self.sources) - versions
        self.ok.setEnabled(versions > 0)
        self.remove_button.setEnabled(bool(self.sources))
        text = f"{versions} versions of the text, {tables} comment tables."
        if self.sources and not versions:
            text += " Add at least one version of the text."
        self.message.setText("\n".join([text, *(problems or [])]))

    def _set_kind(self, source: WordSource, is_comments: bool) -> None:
        source.is_comments = is_comments
        self._fill()

    def accept(self) -> None:
        for source in self.sources:
            source.name = source.name.strip() or source.path.stem
        super().accept()
