"""Observations panel: follow-up of the selected part of the standard."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.drafting import apply_proposal, can_apply
from normia.core.markup import plain_text
from normia.core.models import Article, Kind, Observation, Purpose, Standard, State
from normia.core.observations import (
    is_outdated,
    new_observation,
    observations_in,
    propose,
    target_article,
)
from normia.core.outline import Entry, reference, walk
from normia.gui.richtext import RichText
from normia.gui.theme import colour
from normia.gui.versions import changes_html

ALL, ACTIVE = "All observations", "Open and under discussion"


def today() -> str:
    return QDate.currentDate().toString(Qt.DateFormat.ISODate)


class ProposalDialog(QDialog):
    """Write a new text on the left and see the changes on the right."""

    def __init__(self, article: Article, observation: Observation, title: str, pictures, parent):
        super().__init__(parent)
        self.setWindowTitle(f"New text for {title}")
        self.resize(1000, 620)
        self._article = article
        self._pictures = pictures
        proposal = observation.proposal
        self.body = QPlainTextEdit(proposal.body if proposal else article.body)
        self.notes = QPlainTextEdit(proposal.notes if proposal else article.notes)
        self.changes = RichText()
        left = QWidget()
        form = QVBoxLayout(left)
        form.setContentsMargins(0, 0, 0, 0)
        for label, widget, share in (("Text", self.body, 3), ("Notes", self.notes, 1)):
            form.addWidget(QLabel(label))
            form.addWidget(widget, share)
            widget.textChanged.connect(self._show_changes)
        right = QWidget()
        preview = QVBoxLayout(right)
        preview.setContentsMargins(0, 0, 0, 0)
        preview.addWidget(QLabel("Changes from the current text"))
        preview.addWidget(self.changes)
        splitter = QSplitter(childrenCollapsible=False)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([500, 500])
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        back = buttons.addButton("Back to the current text", QDialogButtonBox.ButtonRole.ResetRole)
        back.clicked.connect(self._reset)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(splitter, 1)
        layout.addWidget(buttons)
        self._show_changes()

    def _reset(self) -> None:
        self.body.setPlainText(self._article.body)
        self.notes.setPlainText(self._article.notes)

    def _show_changes(self) -> None:
        widest = self.changes.widest()
        html = ""
        for title, old, new in (
            ("Text", self._article.body, self.body.toPlainText()),
            ("Notes", self._article.notes, self.notes.toPlainText()),
        ):
            changed = changes_html(old, new, self._pictures, widest) if old != new else ""
            html += f"<p><b>{title}</b></p><p>{changed or '<i>No change</i>'}</p>"
        self.changes.show_html(html, self._pictures)


class ObservationsPanel(QWidget):
    edited = Signal()
    node_requested = Signal(object)  # UUID
    text_changed = Signal()  # a proposal was put into the standard
    new_step = Signal()  # what comes now is undone separately

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._entry: Entry | None = None
        self._shown: list[Observation] = []
        self._references: dict = {}
        self._filling = False

        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.view = QComboBox()
        self.view.addItems([ALL, ACTIVE, *(f"For: {purpose}" for purpose in Purpose)])
        self.view.currentIndexChanged.connect(lambda _: self.refresh())
        self.new_button = QPushButton("New observation")
        self.new_button.clicked.connect(lambda: self.add())
        top = QHBoxLayout()
        top.addWidget(self.view, 1)
        top.addWidget(self.new_button)

        self.list = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.list.setHeaderLabels(["Place", "Kind", "For", "State", "Text"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.list.currentItemChanged.connect(lambda *_: self._show_current())
        self.list.itemDoubleClicked.connect(lambda *_: self._go_to_place())

        self.kind = self._choice(Kind)
        self.purpose = self._choice(Purpose)
        self.state = self._choice(State)
        self.author, self.date, self.source = QLineEdit(), QLineEdit(), QLineEdit()
        for line in (self.author, self.date, self.source):
            line.textEdited.connect(lambda _: self._write())
        self.text = QPlainTextEdit(
            placeholderText="What is wrong, unclear or missing, and why", tabChangesFocus=True
        )
        self.text.textChanged.connect(self._write)
        self.proposal = RichText()
        self.propose_button = QPushButton()
        self.propose_button.clicked.connect(lambda: self._propose())
        self.apply_button = QPushButton("Put into the text")
        self.apply_button.clicked.connect(lambda: self._apply())
        self.place_button = QPushButton()
        self.place_button.clicked.connect(lambda: self._place_here())
        self.delete_button = QPushButton("Delete…")
        self.delete_button.clicked.connect(lambda: self._delete())

        self.form = QWidget()
        layout = QVBoxLayout(self.form)
        layout.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        fields = (
            ("Kind", self.kind), ("For", self.purpose), ("State", self.state),
            ("Author", self.author), ("Date", self.date),
        )  # fmt: skip
        for position, (label, widget) in enumerate(fields):
            row, column = divmod(position, 2)
            grid.addWidget(QLabel(label), row, 2 * column)
            grid.addWidget(widget, row, 2 * column + 1)
            grid.setColumnStretch(2 * column + 1, 1)
        layout.addLayout(grid)
        source = QFormLayout()
        source.addRow("Source", self.source)
        layout.addLayout(source)
        layout.addWidget(self.text, 2)
        self.proposal_title = QLabel("Proposed text")
        layout.addWidget(self.proposal_title)
        layout.addWidget(self.proposal, 2)
        buttons = QHBoxLayout()
        for button in (self.propose_button, self.apply_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        others = QHBoxLayout()
        for button in (self.place_button, self.delete_button):
            others.addWidget(button)
        layout.addLayout(others)

        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(self.list)
        splitter.addWidget(self.form)
        splitter.setSizes([220, 480])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.heading)
        outer.addLayout(top)
        outer.addWidget(splitter, 1)

    def _choice(self, values) -> QComboBox:
        box = QComboBox()
        for value in values:
            box.addItem(value.value[0].upper() + value.value[1:], value)
        box.activated.connect(lambda _: self._write())
        return box

    # --- display -------------------------------------------------------------------------

    def current(self) -> Observation | None:
        index = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self._shown[index] if 0 <= index < len(self._shown) else None

    def show_entry(self, standard: Standard, entry: Entry | None) -> None:
        self._standard, self._entry = standard, entry
        self.refresh()

    def refresh(self, select: Observation | None = None) -> None:
        selected = select or self.current()
        self._references = {e.node.id: reference(e) for e in walk(self._standard)}
        index = self.view.currentIndex()
        purpose = list(Purpose)[index - 2] if index >= 2 else None
        self._shown = []
        if self._entry is not None:
            node_id = self._entry.node.id
            self._shown = observations_in(self._standard, node_id, purpose, index == 1)
        self.list.blockSignals(True)
        self.list.clear()
        for observation in self._shown:
            item = QTreeWidgetItem()
            self._fill_row(item, observation)
            self.list.addTopLevelItem(item)
        if self._shown:
            position = next((i for i, o in enumerate(self._shown) if o is selected), 0)
            self.list.setCurrentItem(self.list.topLevelItem(position))
        self.list.blockSignals(False)
        where = reference(self._entry) if self._entry and self._entry.parent else "whole document"
        count = len(self._shown)
        self.heading.setText(f"{count} observation{'s' if count != 1 else ''}: {where}")
        self.new_button.setEnabled(self._entry is not None)
        self._show_current()

    def _place(self, observation: Observation) -> str:
        names = [self._references.get(t, "text that is gone") for t in observation.targets]
        return ", ".join(names) or "Document"

    def _fill_row(self, item: QTreeWidgetItem, observation: Observation) -> None:
        excerpt = " ".join(plain_text(observation.text).split())[:120]
        texts = [
            self._place(observation),
            observation.kind,
            observation.purpose,
            observation.state,
            excerpt,
        ]
        for column, text in enumerate(texts):
            item.setText(column, text)

    def _show_current(self) -> None:
        observation = self.current()
        self._filling = True
        self.form.setEnabled(observation is not None)
        shown = observation or Observation()
        for box, value in (
            (self.kind, shown.kind),
            (self.purpose, shown.purpose),
            (self.state, shown.state),
        ):
            box.setCurrentIndex(box.findData(value))
        for line, value in (
            (self.author, shown.author),
            (self.date, shown.date),
            (self.source, shown.source),
        ):
            if line.text() != value:
                line.setText(value)
        if self.text.toPlainText() != shown.text:  # keep the cursor while typing
            self.text.setPlainText(shown.text)
        self._filling = False
        self._show_proposal(observation)
        where = reference(self._entry) if self._entry and self._entry.parent else "whole document"
        self.place_button.setText(f"Move to: {where}")

    def _show_proposal(self, observation: Observation | None) -> None:
        article = target_article(self._standard, observation) if observation else None
        proposal = observation.proposal if observation else None
        self.propose_button.setEnabled(article is not None)
        self.apply_button.setEnabled(
            observation is not None and can_apply(self._standard, observation)
        )
        applied = observation.applied if observation else ""
        self.proposal_title.setText(
            f"Proposed text, in the standard since {applied}" if applied else "Proposed text"
        )
        self.propose_button.setText("Change the proposal…" if proposal else "Propose a new text…")
        if proposal is None:
            hint = "None yet." if article else "Only possible for a single article."
            self.proposal.setHtml(f"<p><i>{hint if observation else ''}</i></p>")
            return
        html = ""
        if is_outdated(observation, article):
            html += (
                f'<p style="color:{colour("warning")}"><b>The text was changed after this '
                "proposal was written. Please check it.</b></p>"
            )
        pictures, widest = self._standard.pictures, self.proposal.widest()
        for title, old, new in (
            ("", proposal.old_body, proposal.body),
            ("<b>Notes:</b> ", proposal.old_notes, proposal.notes),
        ):
            if old != new:
                html += f"<p>{title}{changes_html(old, new, pictures, widest)}</p>"
        self.proposal.show_html(html, pictures)

    # --- changes -------------------------------------------------------------------------

    def add(self) -> None:
        if self._entry is None:
            return
        observation = new_observation(self._standard, self._entry.node.id, today())
        self.show_observation(observation)
        self.edited.emit()
        self.text.setFocus()

    def show_observation(self, observation: Observation) -> None:
        self.view.blockSignals(True)
        self.view.setCurrentIndex(0)  # a filter could hide it
        self.view.blockSignals(False)
        self.refresh(observation)

    def _write(self) -> None:
        observation = self.current()
        if self._filling or observation is None:
            return
        observation.kind = self.kind.currentData()
        observation.purpose = self.purpose.currentData()
        observation.state = self.state.currentData()
        observation.author = self.author.text()
        observation.date = self.date.text()
        observation.source = self.source.text()
        observation.text = self.text.toPlainText()
        self._fill_row(self.list.currentItem(), observation)
        self.edited.emit()

    def _propose(self) -> None:
        observation = self.current()
        article = target_article(self._standard, observation) if observation else None
        if article is None:
            return
        place = self._place(observation)
        dialog = ProposalDialog(article, observation, place, self._standard.pictures, self)
        if dialog.exec():
            body, notes = dialog.body.toPlainText(), dialog.notes.toPlainText()
            propose(observation, article, body, notes)
            self.edited.emit()
            self._show_proposal(observation)

    def _apply(self) -> None:
        observation = self.current()
        if observation is None or not can_apply(self._standard, observation):
            return
        if is_outdated(observation, target_article(self._standard, observation)):
            answer = QMessageBox.question(
                self,
                "Put into the text",
                "The text was changed after this proposal was written. The proposal replaces "
                "those later changes. Go on?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.new_step.emit()
        apply_proposal(self._standard, observation, today())
        self.edited.emit()
        self.refresh(observation)
        self.text_changed.emit()

    def _place_here(self) -> None:
        observation = self.current()
        if observation is None or self._entry is None:
            return
        observation.targets = [self._entry.node.id] if self._entry.parent else []
        self.edited.emit()
        self.refresh(observation)

    def _delete(self) -> None:
        observation = self.current()
        if observation is None:
            return
        question = "Delete this observation?"
        answer = QMessageBox.question(self, "Delete", question)
        if answer == QMessageBox.StandardButton.Yes:
            self.new_step.emit()
            rest = [o for o in self._standard.observations if o is not observation]
            self._standard.observations[:] = rest
            self.edited.emit()
            self.refresh()

    def _go_to_place(self) -> None:
        observation = self.current()
        if observation is not None and observation.targets:
            self.node_requested.emit(observation.targets[0])
