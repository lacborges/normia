"""Versions of the standard with their changes, like the log of git."""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.baselines import Change, ChangeKind, changes, history
from normia.core.drafting import reasons, set_cause
from normia.core.importing.source import summary as source_summary
from normia.core.markup import plain_text
from normia.core.models import Baseline, Standard
from normia.gui.reasons import ReasonsDialog
from normia.gui.richtext import RichText
from normia.gui.versions import changes_html


def summary(found: list[Change]) -> str:
    counts = Counter(change.kind for change in found)
    return ", ".join(f"{counts[kind]} {kind}" for kind in ChangeKind if counts[kind]) or "none"


class HistoryPanel(QWidget):
    edited = Signal()
    node_requested = Signal(object)  # UUID
    save_requested = Signal()
    report_requested = Signal(object, object)  # version, the one before

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._steps: list[tuple[Baseline | None, Baseline | None]] = []
        self._changes: list[Change] = []

        self.list = self._tree(["Version", "Date", "Changes", "Note"])
        self.list.currentItemChanged.connect(lambda *_: self._show_version())
        self.save_button = QPushButton("Save the present text as a version…")
        self.save_button.clicked.connect(lambda: self.save_requested.emit())
        self.report_button = QPushButton("Changes in Word…")
        self.report_button.clicked.connect(lambda: self._report())
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.report_button)
        buttons.addStretch()
        self.name, self.note = QLineEdit(), QLineEdit(placeholderText="What this version is about")
        self.name.textEdited.connect(lambda _: self._write())
        self.note.textEdited.connect(lambda _: self._write())
        form = QFormLayout()
        form.addRow("Name", self.name)
        form.addRow("Note", self.note)
        self.source = QLabel(wordWrap=True)
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Source", self.source)
        self.changes_title = QLabel()
        self.changes_title.setTextFormat(Qt.TextFormat.PlainText)
        self.changes = self._tree(["Change", "Reasons", "Place", "Text"])
        self.changes.currentItemChanged.connect(lambda *_: self._show_change())
        self.changes.itemDoubleClicked.connect(lambda *_: self._go_to())
        self.text = RichText()
        self.reasons_button = QPushButton("Reasons of this change…")
        self.reasons_button.clicked.connect(lambda: self._choose_reasons())

        upper = QWidget()
        layout = QVBoxLayout(upper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(buttons)
        layout.addWidget(self.list)
        layout.addLayout(form)
        middle = QWidget()
        layout = QVBoxLayout(middle)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.changes_title)
        layout.addWidget(self.changes)
        layout.addWidget(self.reasons_button)
        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        for widget in (upper, middle, self.text):
            splitter.addWidget(widget)
        splitter.setSizes([260, 260, 240])
        outer = QVBoxLayout(self)
        outer.addWidget(splitter)

    def _tree(self, titles: list[str]) -> QTreeWidget:
        tree = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        tree.setHeaderLabels(titles)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        return tree

    def show_standard(self, standard: Standard) -> None:
        self._standard = standard
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        standard = self._standard
        row = max(self.list.indexOfTopLevelItem(self.list.currentItem()), 0)
        self._steps = history(standard)
        oldest = standard.baselines[0] if standard.baselines else None
        self._steps.append((oldest, None))
        self.list.blockSignals(True)
        self.list.clear()
        for version, before in self._steps:
            text = summary(changes(standard, version, before)) if before else "first version"
            item = QTreeWidgetItem(["", "", text, ""])
            self._fill_row(item, version)
            self.list.addTopLevelItem(item)
        self.list.setCurrentItem(self.list.topLevelItem(min(row, len(self._steps) - 1)))
        self.list.blockSignals(False)
        self._show_version()

    def _fill_row(self, item: QTreeWidgetItem, version: Baseline | None) -> None:
        standard = self._standard
        if version is None:
            values = (standard.version, standard.version_date, standard.version_note)
            name = f"{values[0]} (current text)" if values[0] else "Current text"
        else:
            values = (version.title, version.date, version.note)
            name = version.title
        item.setText(0, name)
        item.setText(1, values[1][:10])
        item.setText(3, values[2])

    def current(self) -> tuple[Baseline | None, Baseline | None]:
        index = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self._steps[index] if 0 <= index < len(self._steps) else (None, None)

    def _show_version(self) -> None:
        version, before = self.current()
        self.name.setText(version.title if version else self._standard.version)
        self.note.setText(version.note if version else self._standard.version_note)
        self.source.setText(source_summary(version.source if version else self._standard.source))
        self.report_button.setEnabled(before is not None)
        self._changes = changes(self._standard, version, before) if before else []
        since = f"Changes since {before.title}" if before else "The first version has no changes"
        self.changes_title.setText(since)
        row = self.changes.indexOfTopLevelItem(self.changes.currentItem())
        self.changes.blockSignals(True)
        self.changes.clear()
        for change in self._changes:
            text = " ".join(plain_text(change.new_text or change.old_text).split())[:120]
            why = self._reasons_text(change)
            self.changes.addTopLevelItem(
                QTreeWidgetItem([change.kind, why, plain_text(change.place), text])
            )
        if self._changes:
            place = min(max(row, 0), len(self._changes) - 1)
            self.changes.setCurrentItem(self.changes.topLevelItem(place))
        self.changes.blockSignals(False)
        self._show_change()

    def _change(self) -> Change | None:
        index = self.changes.indexOfTopLevelItem(self.changes.currentItem())
        return self._changes[index] if 0 <= index < len(self._changes) else None

    def _reasons_text(self, change: Change) -> str:
        version, before = self.current()
        found = reasons(self._standard, change.node_id, version, before)
        if found.is_linked:
            names = [c.label for c in found.comments] + ["observation" for _ in found.observations]
            return ", ".join(names[:3] + (["…"] if len(names) > 3 else [])) or found.note[:40]
        count = len(found.possible_comments) + len(found.possible_observations)
        return f"{count} possible" if count else ""

    def _choose_reasons(self) -> None:
        change = self._change()
        version, before = self.current()
        if change is None or before is None:
            return
        found = reasons(self._standard, change.node_id, version, before)
        dialog = ReasonsDialog(found, change.place, self)
        if dialog.exec():
            self.set_reasons(
                change, dialog.chosen("comment"), dialog.chosen("observation"), dialog.note.text()
            )

    def set_reasons(self, change: Change, comments, observations, note: str) -> None:
        version, _ = self.current()
        set_cause(self._standard, change.node_id, version, comments, observations, note)
        self.changes.currentItem().setText(1, self._reasons_text(change))
        self.edited.emit()

    def _show_change(self) -> None:
        change = self._change()
        self.reasons_button.setEnabled(change is not None)
        html = ""
        if change is not None:
            pictures, widest = self._standard.pictures, self.text.widest()
            html = changes_html(change.old_text, change.new_text, pictures, widest)
        self.text.show_html(f"<p>{html}</p>", self._standard.pictures)

    def _write(self) -> None:
        version, _ = self.current()
        if version is None:
            self._standard.version = self.name.text()
            self._standard.version_note = self.note.text()
        else:
            version.title, version.note = self.name.text(), self.note.text()
        self._fill_row(self.list.currentItem(), version)
        self.edited.emit()

    def _report(self) -> None:
        version, before = self.current()
        if before is not None:
            self.report_requested.emit(version, before)

    def _go_to(self) -> None:
        change = self._change()
        if change is not None:
            self.node_requested.emit(change.node_id)
