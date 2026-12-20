"""National annexes: the choices of the countries beside the text of the standard."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.annexes import FOR_ANNEXES, FOR_ARTICLES, Row, confirm, rows, set_choice
from normia.core.markup import plain_text
from normia.core.models import Article, Choice, NationalAnnex, Section, Standard
from normia.core.outline import Entry
from normia.gui.richtext import RichText
from normia.gui.versions import changes_html

COLOURS = {
    Choice.UNDECIDED: "#8a8a8a",
    Choice.RECOMMENDED: "#3a9d4f",
    Choice.NATIONAL: "#e0a800",
    Choice.INFORMATION: "#3b7dcc",
    Choice.NORMATIVE: "#3a9d4f",
    Choice.INFORMATIVE: "#3b7dcc",
    Choice.NOT_APPLICABLE: "#cc3b3b",
}


def status(row: Row) -> str:
    return f"{row.status} – to be checked" if row.must_be_checked else str(row.status)


class AnnexDialog(QDialog):
    """Name and introduction of a national annex."""

    def __init__(self, annex: NationalAnnex, parent=None):
        super().__init__(parent)
        self.setWindowTitle("National annex")
        self.resize(520, 360)
        self.annex = annex
        self.fields = {
            "country": QLineEdit(annex.country, placeholderText="CH"),
            "code": QLineEdit(annex.code, placeholderText="SN EN 1234-1/NA"),
            "title": QLineEdit(annex.title),
            "edition": QLineEdit(annex.edition),
        }
        self.introduction = QPlainTextEdit(annex.introduction, tabChangesFocus=True)
        form = QFormLayout()
        for name, widget in self.fields.items():
            form.addRow(name.capitalize(), widget)
        form.addRow("Introduction", self.introduction)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.fields["country"].textChanged.connect(lambda _: self._check())
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self._check()

    def _check(self) -> None:
        self.ok.setEnabled(bool(self.fields["country"].text().strip()))

    def accept(self) -> None:
        for name, widget in self.fields.items():
            setattr(self.annex, name, widget.text().strip())
        self.annex.introduction = self.introduction.toPlainText()
        super().accept()


class AnnexesPanel(QWidget):
    edited = Signal()
    node_requested = Signal(object)  # UUID
    country_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._entry: Entry | None = None
        self._rows: list[Row] = []
        self._filling = False

        self.country = QComboBox()
        self.country.currentIndexChanged.connect(lambda _: self._country_changed())
        self.add_button = QPushButton("Add a country…")
        self.add_button.clicked.connect(lambda: self.country_requested.emit())
        top = QHBoxLayout()
        top.addWidget(self.country, 1)
        top.addWidget(self.add_button)
        self.is_open = QCheckBox("This part is open to national choice")
        self.is_open.clicked.connect(self._mark)
        self.information_button = QPushButton("Add national information here")
        self.information_button.clicked.connect(lambda: self._add_information())

        self.list = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.list.setHeaderLabels(["Country", "Place", "Choice", "Text"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.list.currentItemChanged.connect(lambda *_: self._show_current())
        self.list.itemDoubleClicked.connect(lambda *_: self._go_to_place())

        self.choice = QComboBox()
        self.choice.activated.connect(lambda _: self._write())
        self.text = QPlainTextEdit(placeholderText="Text of the national annex")
        self.rationale = QPlainTextEdit(placeholderText="Reasons, not published")
        for widget in (self.text, self.rationale):
            widget.setTabChangesFocus(True)
            widget.textChanged.connect(self._write)
        self.warning = RichText()
        self.confirm_button = QPushButton("Checked: the choice is still right")
        self.confirm_button.clicked.connect(lambda: self._confirm())
        self.form = QWidget()
        form = QFormLayout(self.form)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Choice", self.choice)
        form.addRow("National text", self.text)
        form.addRow("Reasons", self.rationale)
        form.addRow(self.warning)
        form.addRow(self.confirm_button)

        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(self.list)
        splitter.addWidget(self.form)
        splitter.setSizes([260, 420])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.is_open)
        layout.addWidget(self.information_button)
        layout.addWidget(splitter, 1)

    # --- display -------------------------------------------------------------------------

    def annex(self) -> NationalAnnex | None:
        """The chosen country, or None for all."""
        index = self.country.currentIndex() - 1
        annexes = self._standard.national_annexes
        return annexes[index] if 0 <= index < len(annexes) else None

    def current(self) -> Row | None:
        index = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self._rows[index] if 0 <= index < len(self._rows) else None

    def show_entry(self, standard: Standard, entry: Entry | None) -> None:
        self._standard, self._entry = standard, entry
        self.refresh()

    def choose(self, annex: NationalAnnex | None) -> None:
        self._fill_countries()
        annexes = self._standard.national_annexes
        index = next((i for i, a in enumerate(annexes) if a is annex), -1)
        self.country.setCurrentIndex(index + 1)
        self.refresh(annex)

    def _fill_countries(self) -> None:
        names = ["All countries", *(a.country for a in self._standard.national_annexes)]
        if names == [self.country.itemText(i) for i in range(self.country.count())]:
            return
        chosen = self.country.currentText()
        self.country.blockSignals(True)
        self.country.clear()
        self.country.addItems(names)
        self.country.setCurrentIndex(max(self.country.findText(chosen), 0))
        self.country.blockSignals(False)

    def refresh(self, select: NationalAnnex | None = None) -> None:
        before = self.current()
        self._fill_countries()
        entry = self._entry
        node = entry.node if entry else None
        can_choose = isinstance(node, Article | Section)
        self.is_open.setEnabled(can_choose)
        self.is_open.setChecked(can_choose and node.national_choice)
        self._rows = rows(self._standard, node.id, self.annex()) if entry else []
        countries = len(self._standard.national_annexes)
        known = can_choose and any(
            r.entry and r.entry.node.id == node.id and r.annex is self._single() for r in self._rows
        )
        self.information_button.setEnabled(can_choose and self._single() is not None and not known)
        self.information_button.setToolTip(
            "Choose a country first" if countries > 1 and self._single() is None else ""
        )
        self.list.blockSignals(True)
        self.list.clear()
        chosen = 0
        for i, row in enumerate(self._rows):
            item = QTreeWidgetItem()
            self._fill_row(item, row)
            self.list.addTopLevelItem(item)
            same = before and row.annex is before.annex and row.place == before.place
            if same or (select is not None and row.annex is select and not chosen):
                chosen = i
        if self._rows:
            self.list.setCurrentItem(self.list.topLevelItem(chosen))
        self.list.blockSignals(False)
        self._show_current()

    def _single(self) -> NationalAnnex | None:
        annexes = self._standard.national_annexes
        return self.annex() or (annexes[0] if len(annexes) == 1 else None)

    def _fill_row(self, item: QTreeWidgetItem, row: Row) -> None:
        text = " ".join(plain_text(row.choice.text).split())[:120] if row.choice else ""
        for column, value in enumerate((row.annex.country, row.place, status(row), text)):
            item.setText(column, value)
        item.setForeground(2, QColor("#cc3b3b" if row.must_be_checked else COLOURS[row.status]))

    def _show_current(self) -> None:
        row = self.current()
        self._filling = True
        self.form.setEnabled(row is not None)
        is_annex = row is not None and row.entry and isinstance(row.entry.node, Section)
        values = FOR_ANNEXES if is_annex else FOR_ARTICLES
        self.choice.clear()
        for value in values:
            self.choice.addItem(value.value[0].upper() + value.value[1:], value)
        self.choice.setCurrentIndex(max(self.choice.findData(row.status if row else ""), 0))
        choice = row.choice if row else None
        for widget, text in (
            (self.text, choice.text if choice else ""),
            (self.rationale, choice.rationale if choice else ""),
        ):
            if widget.toPlainText() != text:
                widget.setPlainText(text)
        self._filling = False
        self._show_warning(row)

    def _show_warning(self, row: Row | None) -> None:
        shown = row is not None and row.must_be_checked
        self.warning.setVisible(shown)
        self.confirm_button.setVisible(shown and row.entry is not None)
        for widget in (self.choice, self.text, self.rationale):
            widget.setEnabled(row is not None and row.entry is not None)
        if not shown:
            return
        pictures = self._standard.pictures
        if row.entry is None:
            html = "<b>This place does not exist any more in the standard. It was:</b><br>"
            old = new = row.choice.parent_text
        else:
            html = "<b>The standard was changed after this choice:</b><br>"
            old = row.choice.parent_text
            new = row.entry.node
            new = old if isinstance(new, Section) else _text(new)
        if not old.startswith("sha256:"):
            html += changes_html(old, new, pictures, self.warning.widest())
        self.warning.show_html(f"<p>{html}</p>", pictures)

    # --- changes -------------------------------------------------------------------------

    def _country_changed(self) -> None:
        self.refresh()

    def _mark(self, checked: bool) -> None:
        if self._entry is not None and isinstance(self._entry.node, Article | Section):
            self._entry.node.national_choice = checked
            self.edited.emit()
            self.refresh()

    def _add_information(self) -> None:
        annex = self._single()
        if annex is not None and self._entry is not None:
            set_choice(annex, self._entry, Choice.INFORMATION, "", "")
            self.edited.emit()
            self.refresh(annex)
            self.text.setFocus()

    def _write(self) -> None:
        row = self.current()
        if self._filling or row is None or row.entry is None:
            return
        texts = self.text.toPlainText(), self.rationale.toPlainText()
        choice = set_choice(row.annex, row.entry, self.choice.currentData(), *texts)
        index = self._rows.index(row)
        self._rows[index] = Row(row.annex, row.entry, choice)
        self._fill_row(self.list.currentItem(), self._rows[index])
        self._show_warning(self._rows[index])
        self.edited.emit()

    def _confirm(self) -> None:
        row = self.current()
        if row is not None and row.choice and row.entry:
            confirm(row.choice, row.entry)
            self.edited.emit()
            self.refresh()

    def _go_to_place(self) -> None:
        row = self.current()
        if row is not None and row.entry is not None:
            self.node_requested.emit(row.entry.node.id)


def _text(node: Article) -> str:
    return "\n\n".join(part for part in (node.title, node.body, node.notes) if part)


class ChoicesTable(QWidget):
    """Every place open to national choice, with a column for each country."""

    chosen = Signal(object, object)  # UUID or None, NationalAnnex

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self._cells: dict[tuple[int, int], Row] = {}
        self.hint = QLabel(wordWrap=True)
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellClicked.connect(self._click)
        layout = QVBoxLayout(self)
        layout.addWidget(self.hint)
        layout.addWidget(self.table, 1)

    def show_standard(self, standard: Standard) -> None:
        self._standard = standard
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        annexes = self._standard.national_annexes
        found = rows(self._standard, self._standard.id)
        places = list(dict.fromkeys(row.place for row in found))
        self._cells = {}
        self.table.clear()
        self.table.setColumnCount(len(annexes))
        self.table.setRowCount(len(places))
        self.table.setHorizontalHeaderLabels([annex.country for annex in annexes])
        self.table.setVerticalHeaderLabels(places)
        for row in found:
            at = places.index(row.place), next(i for i, a in enumerate(annexes) if a is row.annex)
            item = QTableWidgetItem(status(row))
            item.setForeground(QColor("#cc3b3b" if row.must_be_checked else COLOURS[row.status]))
            if row.choice and row.choice.text:
                item.setToolTip(plain_text(row.choice.text)[:500])
            self.table.setItem(*at, item)
            self._cells[at] = row
        self.table.resizeColumnsToContents()
        done = sum(row.status is not Choice.UNDECIDED for row in found)
        check = sum(row.must_be_checked for row in found)
        self.hint.setText(
            f"{done} of {len(found)} choices are made, {check} must be checked because the "
            "standard was changed. Click a cell to work on it."
            if annexes
            else "No country yet. Add one in the menu National annexes."
        )

    def _click(self, row: int, column: int) -> None:
        cell = self._cells.get((row, column))
        if cell is not None:
            self.chosen.emit(cell.entry.node.id if cell.entry else None, cell.annex)
