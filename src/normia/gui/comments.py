"""Comments panel: the comments on the selected part of the standard."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.comments import View, comments_in, place
from normia.core.models import Comment, Decision, Standard
from normia.core.outline import Entry, reference, walk

COLOURS = {
    Decision.ACCEPTED: "#3a9d4f",
    Decision.PARTLY_ACCEPTED: "#e0a800",
    Decision.REFUSED: "#cc3b3b",
    Decision.OPEN: "#3b7dcc",
    Decision.TO_CHECK: "#8a8a8a",
}


def _dot(colour: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(colour))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(1, 1, 10, 10)
    painter.end()
    return QIcon(pixmap)


class CommentsPanel(QWidget):
    edited = Signal()
    node_requested = Signal(object)  # UUID

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._entry: Entry | None = None
        self._references: dict = {}
        self._shown: list[Comment] = []
        self._icons = {decision: _dot(colour) for decision, colour in COLOURS.items()}

        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.view = QComboBox()
        self.view.addItems([view.value for view in View])
        self.view.currentTextChanged.connect(lambda _: self._fill())

        self.list = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.list.setHeaderLabels(["No.", "Place", "Type", "Decision", "Comment"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.list.currentItemChanged.connect(lambda *_: self._show_details())
        self.list.itemDoubleClicked.connect(lambda *_: self._go_to_place())

        self.details = QTextBrowser()
        self.decision = QComboBox()
        for decision in Decision:
            self.decision.addItem(self._icons[decision], decision.value.capitalize(), decision)
        self.decision.activated.connect(lambda _: self._change_decision())
        self.place_button = QPushButton()
        self.place_button.clicked.connect(lambda: self._place_here())
        form = QFormLayout()
        form.addRow("Decision", self.decision)
        form.addRow("Place", self.place_button)

        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.addWidget(self.details)
        lower_layout.addLayout(form)
        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(self.list)
        splitter.addWidget(lower)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.heading)
        layout.addWidget(self.view)
        layout.addWidget(splitter, 1)

    def current(self) -> Comment | None:
        index = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self._shown[index] if 0 <= index < len(self._shown) else None

    def show_entry(self, standard: Standard, entry: Entry | None) -> None:
        same_list = (
            standard is self._standard and self.view.currentText() == View.PLACE_TO_CHECK.value
        )
        self._standard = standard
        self._entry = entry
        if same_list and self._shown:
            self._update_place_button()  # keep the comment that is being placed
        else:
            self._fill()

    def refresh(self) -> None:
        """The standard has changed."""
        self._fill()

    def _fill(self) -> None:
        selected = self.current()
        position = self.list.indexOfTopLevelItem(self.list.currentItem())
        view = View(self.view.currentText())
        self._references = {e.node.id: reference(e) for e in walk(self._standard)}
        node_id = self._entry.node.id if self._entry else None
        if node_id is None and view is not View.PLACE_TO_CHECK:
            shown = []
        else:
            shown = comments_in(self._standard, node_id or self._standard.id, view)
        self.list.blockSignals(True)
        self.list.clear()
        self._shown = shown
        for comment in shown:
            excerpt = " ".join(comment.text.split())[:120]
            item = QTreeWidgetItem(
                [
                    comment.label,
                    self._place(comment),
                    " ".join(comment.kind.split()),
                    comment.decision,
                    excerpt,
                ]
            )
            item.setIcon(3, self._icons[comment.decision])
            self.list.addTopLevelItem(item)
        if shown:
            # After placing a comment the next one takes its position in the list.
            found = next((i for i, c in enumerate(shown) if c is selected), None)
            index = found if found is not None else min(max(position, 0), len(shown) - 1)
            self.list.setCurrentItem(self.list.topLevelItem(index))
        self.list.blockSignals(False)
        where = "whole document"
        if view is not View.PLACE_TO_CHECK and self._entry and self._entry.parent:
            where = reference(self._entry)
        self.heading.setText(f"{len(shown)} comment{'s' if len(shown) != 1 else ''}: {where}")
        self._show_details()

    def _place(self, comment: Comment) -> str:
        names = [
            self._references[t] or "Document" for t in comment.targets if t in self._references
        ]
        text = ", ".join(names) or "None"
        return text if comment.place_is_certain else f"{text} ?"

    def _show_details(self) -> None:
        comment = self.current()
        self.decision.setEnabled(comment is not None)
        self._update_place_button()
        if comment is None:
            self.details.clear()
            return
        self.decision.setCurrentIndex(self.decision.findData(comment.decision))
        written = " / ".join(p for p in (comment.line, comment.clause, comment.paragraph) if p)
        parts = [
            ("Comment", comment.text),
            ("Proposed change", comment.proposal),
            ("Observations", comment.observations),
            ("Place as written", written),
        ]
        self.details.setHtml(
            "".join(
                f"<p><b>{title}</b><br>{escape(text).replace(chr(10), '<br>') or '–'}</p>"
                for title, text in parts
            )
        )

    def _update_place_button(self) -> None:
        self.place_button.setEnabled(self.current() is not None and self._entry is not None)
        where = reference(self._entry) if self._entry and self._entry.parent else "whole document"
        self.place_button.setText(f"Place on: {where}")

    def _change_decision(self) -> None:
        comment = self.current()
        if comment is not None and comment.decision is not self.decision.currentData():
            comment.decision = self.decision.currentData()
            self.edited.emit()

    def _place_here(self) -> None:
        comment = self.current()
        if comment is not None and self._entry is not None:
            place(comment, self._entry.node.id)
            self.edited.emit()

    def _go_to_place(self) -> None:
        comment = self.current()
        if comment is not None and comment.targets:
            self.node_requested.emit(comment.targets[0])
