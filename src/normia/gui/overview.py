"""Overview: what is left to do, by clause and by member body."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from normia.core.markup import plain_text
from normia.core.models import Decision, Standard
from normia.core.overview import Task, by_clause, by_member, tasks
from normia.gui.layout import NARROW
from normia.gui.theme import GREEN, icon

_TASK_ICONS = {
    Task.IMPORT: "import",
    Task.NUMBERING: "section",
    Task.PLACES: "comment",
    Task.DECISIONS: "comment",
    Task.OPEN_COMMENTS: "comment",
    Task.NO_EFFECT: "edit",
    Task.OBSERVATIONS: "observation",
    Task.TO_APPLY: "edit",
    Task.PROPOSALS: "edit",
    Task.CHOICES: "country",
    Task.CHOICES_TO_CHECK: "country",
}


def _title(text: str) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 1.2)
    font.setBold(True)
    label.setFont(font)
    return label


class OverviewPanel(QWidget):
    task_requested = Signal(object)  # Task
    node_requested = Signal(object)  # UUID

    def __init__(self, parent=None):
        super().__init__(parent)
        self._standard = Standard()
        self.tasks = QVBoxLayout()
        self.tasks.setSpacing(0)
        self.clauses = self._table()
        self.clauses.cellClicked.connect(self._clause_clicked)
        self.members = self._table()
        layout = QVBoxLayout(self)
        layout.addWidget(_title("Left to do"))
        layout.addLayout(self.tasks)
        for title, table in (("By clause", self.clauses), ("By member body", self.members)):
            layout.addSpacing(10)
            layout.addWidget(_title(title))
            layout.addWidget(table, 1)

    def _table(self) -> QTableWidget:
        table = QTableWidget()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().hide()
        table.setShowGrid(False)
        return table

    def show_standard(self, standard: Standard) -> None:
        self._standard = standard
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        while self.tasks.count():
            old = self.tasks.takeAt(0).widget()
            old.hide()  # it is deleted a moment later only
            old.deleteLater()
        found = tasks(self._standard)
        for task, count in found.items():
            button = QPushButton(icon(_TASK_ICONS[task]), f"  {count}   {task.value}")
            button.setProperty("link", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, t=task: self.task_requested.emit(t))
            button.setMinimumWidth(NARROW)  # see allow_narrow
            self.tasks.addWidget(button)
        if not found:
            done = QPushButton(icon("done", GREEN), "  Nothing is left to do.")
            done.setProperty("link", True)
            self.tasks.addWidget(done)

        self._clauses = by_clause(self._standard)
        self._fill(
            self.clauses,
            ["Clause", "Comments", "of them open", "Open observations", "Changed"],
            [
                [
                    plain_text(f"{c.section.number}  {c.section.title}".strip()),
                    c.comments,
                    c.open_comments,
                    c.observations,
                    c.changed,
                ]
                for c in self._clauses
            ],
        )
        self._fill(
            self.members,
            ["Member", "Comments", *(decision.value.capitalize() for decision in Decision)],
            [
                [member, counts.total(), *(counts[decision] for decision in Decision)]
                for member, counts in by_member(self._standard).items()
            ],
        )

    def _fill(self, table: QTableWidget, titles: list[str], rows: list[list]) -> None:
        table.setColumnCount(len(titles))
        table.setHorizontalHeaderLabels(titles)
        table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                item = QTableWidgetItem(str(value) if value else "")
                if j:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                else:
                    item.setToolTip(str(value))
                table.setItem(i, j, item)
        table.resizeColumnsToContents()
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    def _clause_clicked(self, row: int, _column: int) -> None:
        self.node_requested.emit(self._clauses[row].section.id)
