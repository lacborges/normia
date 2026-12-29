"""Comments panel: the comments on the selected part of the standard."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.baselines import as_standard, node_text
from normia.core.comments import WHOLE_DOCUMENT, View, comments_in, place
from normia.core.drafting import effects
from normia.core.markup import inline_html, plain_text, to_html
from normia.core.models import Comment, Decision, Standard
from normia.core.observations import observation_of
from normia.core.outline import Entry, reference, walk
from normia.gui.richtext import RichText
from normia.gui.theme import BLUE, GREEN, GREY, RED, YELLOW, dot

EXCERPT = 2000  # characters of the earlier text shown with a comment

COLOURS = {
    Decision.ACCEPTED: GREEN,
    Decision.PARTLY_ACCEPTED: YELLOW,
    Decision.REFUSED: RED,
    Decision.OPEN: BLUE,
    Decision.TO_CHECK: GREY,
}


class CommentsPanel(QWidget):
    edited = Signal()
    node_requested = Signal(object)  # UUID
    follow_up_requested = Signal(object, object)  # Comment, CommentRound

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._entry: Entry | None = None
        self._references: dict = {}  # node id -> reference in the current text
        self._earlier: dict = {}  # baseline id -> node id -> entry
        self._rounds: dict = {}  # comment id -> round
        self._shown: list[Comment] = []
        self._icons = {decision: dot(tint) for decision, tint in COLOURS.items()}

        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.view = QComboBox()
        self.view.addItems([view.value for view in View])
        self.view.currentTextChanged.connect(lambda _: self._fill())

        self.list = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.list.setHeaderLabels(["Round", "No.", "Decision", "Place", "Type", "Comment"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.list.currentItemChanged.connect(lambda *_: self._show_details())
        self.list.itemDoubleClicked.connect(lambda *_: self._go_to_place())

        self.details = RichText()
        self.decision = QComboBox()
        for decision in Decision:
            self.decision.addItem(self._icons[decision], decision.value.capitalize(), decision)
        self.decision.activated.connect(lambda _: self._change_decision())
        self.place_button = QPushButton()
        self.place_button.clicked.connect(lambda: self._place_here())
        form = QFormLayout()
        form.addRow("Decision", self.decision)
        form.addRow("Place", self.place_button)
        self.follow_button = QPushButton()
        self.follow_button.clicked.connect(lambda: self._follow_up())
        form.addRow("Follow-up", self.follow_button)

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
        same_list = standard is self._standard and View(self.view.currentText()) in WHOLE_DOCUMENT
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
        self._earlier = {
            baseline.id: {e.node.id: e for e in walk(as_standard(self._standard, baseline))}
            for baseline in self._standard.baselines
        }
        self._rounds = {c.id: g for g in self._standard.comment_rounds for c in g.comments}
        node_id = self._entry.node.id if self._entry else None
        if node_id is None and view not in WHOLE_DOCUMENT:
            shown = []
        else:
            shown = comments_in(self._standard, node_id or self._standard.id, view)
        self.list.blockSignals(True)
        self.list.clear()
        self._shown = shown
        for comment in shown:
            excerpt = " ".join(plain_text(comment.text).split())[:120]
            item = QTreeWidgetItem(
                [
                    self._rounds[comment.id].date,
                    comment.label,
                    comment.decision,
                    self._place(comment),
                    " ".join(comment.kind.split()),
                    excerpt,
                ]
            )
            item.setIcon(2, self._icons[comment.decision])
            self.list.addTopLevelItem(item)
        if shown:
            # After placing a comment the next one takes its position in the list.
            found = next((i for i, c in enumerate(shown) if c is selected), None)
            index = found if found is not None else min(max(position, 0), len(shown) - 1)
            self.list.setCurrentItem(self.list.topLevelItem(index))
        self.list.blockSignals(False)
        where = "whole document"
        if view not in WHOLE_DOCUMENT and self._entry and self._entry.parent:
            where = reference(self._entry)
        self.heading.setText(f"{len(shown)} comment{'s' if len(shown) != 1 else ''}: {where}")
        self._show_details()

    def _place(self, comment: Comment) -> str:
        names = [
            self._references[t] or "Document" for t in comment.targets if t in self._references
        ]
        text = ", ".join(names)
        if not names:
            before = [reference(entry) for entry in self._commented(comment)]
            text = f"gone, was {', '.join(before)}" if before else "None"
        return text if comment.place_is_certain else f"{text} ?"

    def _commented(self, comment: Comment) -> list[Entry]:
        """The parts of the earlier draft that the comment is about."""
        group = self._rounds.get(comment.id)
        entries = self._earlier.get(group.baseline_id, {}) if group else {}
        return [entries[target] for target in comment.targets if target in entries]

    def _show_details(self) -> None:
        comment = self.current()
        self.decision.setEnabled(comment is not None)
        self.follow_button.setEnabled(comment is not None)
        known = comment is not None and observation_of(self._standard, comment) is not None
        self.follow_button.setText("Show its observation" if known else "Make an observation")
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
        for version, node_id in effects(self._standard, comment):
            place = self._references.get(node_id, "a part that is gone now")
            parts.append(("Led to a change", f"{place} in {version}"))
        for earlier in reversed(comment.history):
            title = f"Earlier decision: {earlier.decision} ({earlier.date[:10]})"
            parts.append((title, earlier.observations))
        for entry in self._commented(comment):
            if entry.parent is not None:
                text = node_text(entry.node)
                text = text if len(text) <= EXCERPT else text[:EXCERPT].rstrip() + " …"
                parts.append((f"Text commented on, {reference(entry)} at that time", text))
        rounds = self._standard.comment_rounds
        group = next((g for g in rounds if any(c is comment for c in g.comments)), None)
        if group is not None:
            files = ", ".join(s.file for s in group.sources) or "not recorded"
            parts.append(("From the table", f"{group.title} – file: {files}"))
        pictures, widest = self._standard.pictures, self.details.widest()
        html = ""
        for title, text in parts:
            html += f"<p><b>{inline_html(title)}</b></p>"
            html += to_html(text, pictures, widest) or "<p>–</p>"
        self.details.show_html(html, pictures)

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

    def _follow_up(self) -> None:
        comment = self.current()
        if comment is not None:
            self.follow_up_requested.emit(comment, self._rounds[comment.id])

    def _go_to_place(self) -> None:
        comment = self.current()
        if comment is not None and comment.targets:
            self.node_requested.emit(comment.targets[0])
