"""Searchable tree of the standard."""

from __future__ import annotations

from collections import Counter
from uuid import UUID

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QHeaderView, QLineEdit, QTreeView, QVBoxLayout, QWidget

from normia.core.markup import plain_text
from normia.core.models import Section, Standard
from normia.core.outline import Entry, matches, walk

ID_ROLE = Qt.ItemDataRole.UserRole + 1
EXCERPT = 70


def label(entry: Entry) -> str:
    node = entry.node
    if isinstance(node, Standard):
        return " – ".join(part for part in (node.code, node.title) if part) or "Untitled standard"
    if isinstance(node, Section):
        return f"{node.number}  {plain_text(node.title) or 'Untitled section'}".strip()
    text = node.title or " ".join(plain_text(node.body).split()) or "Empty article"
    if len(text) > EXCERPT:
        text = text[:EXCERPT].rstrip() + "…"
    return f"({node.number})  {text}" if node.number else text


class _Filter(QSortFilterProxyModel):
    """Keeps matching nodes, their parents, and everything inside a matching section."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRecursiveFilteringEnabled(True)
        self.setAutoAcceptChildRows(True)
        self.query = ""
        self.edited: str | None = None  # stays visible even if it stops matching
        self.entries: dict[str, Entry] = {}

    def set_query(self, query: str) -> None:
        self.query = query.strip()
        self.edited = None
        self.invalidate()

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:
        if not self.query:
            return True
        key = self.sourceModel().index(row, 0, parent).data(ID_ROLE)
        if key is not None and key == self.edited:
            return True
        entry = self.entries.get(key)
        # The root must not match by itself: it would pull in the whole document.
        return entry is not None and entry.parent is not None and matches(entry, self.query)


class StandardTree(QWidget):
    selected = Signal(object)  # UUID of the node, or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.search = QLineEdit(
            placeholderText="Search number, text or tag", clearButtonEnabled=True
        )
        self.search.textChanged.connect(self._filter_changed)
        self.view = QTreeView(uniformRowHeights=True)
        self.view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self._model = QStandardItemModel(self)
        self._filter = _Filter(self)
        self._filter.setSourceModel(self._model)
        self.view.setModel(self._filter)
        self.view.selectionModel().currentChanged.connect(lambda *_: self._emit_selected())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search)
        layout.addWidget(self.view)
        self._items: dict[str, QStandardItem] = {}
        self._counts: dict[str, QStandardItem] = {}
        self._open_points: dict[str, QStandardItem] = {}
        self._changes: dict[str, QStandardItem] = {}
        self._rebuilding = False

    def selected_id(self) -> UUID | None:
        value = self.view.currentIndex().data(ID_ROLE)
        return UUID(value) if value else None

    def show_standard(self, standard: Standard, select: UUID, *, fresh: bool = False) -> None:
        """Rebuild the tree; open branches stay open unless the document is a new one."""
        expanded = set() if fresh else {k for k in self._items if self._is_expanded(k)}
        self._rebuilding = True
        if fresh:
            self.search.clear()
        self._model.clear()
        self._items = {}
        self._counts = {}
        self._open_points = {}
        self._changes = {}
        self._filter.entries = {}
        for entry in walk(standard):
            key = str(entry.node.id)
            item = QStandardItem(label(entry))
            item.setData(key, ID_ROLE)
            self._items[key] = item
            self._filter.entries[key] = entry
            count = QStandardItem()
            count.setData(key, ID_ROLE)
            count.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._counts[key] = count
            open_points = QStandardItem()
            open_points.setData(key, ID_ROLE)
            open_points.setTextAlignment(count.textAlignment())
            self._open_points[key] = open_points
            change = QStandardItem()
            change.setData(key, ID_ROLE)
            self._changes[key] = change
            above = self._items[str(entry.parent.id)] if entry.parent else self._model
            above.appendRow([item, count, open_points, change])
        header = self.view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        for key in expanded | {str(standard.id)}:
            if key in self._items:
                self.view.setExpanded(self._index(key), True)
        self._rebuilding = False
        self.select(select)

    def refresh(self, entry: Entry) -> None:
        key = str(entry.node.id)
        self._filter.edited = key
        self._items[key].setText(label(entry))

    def show_counts(self, comments: Counter[UUID], open_points: Counter[UUID]) -> None:
        """Number of comments and of open observations beside each node."""
        self._model.setHorizontalHeaderLabels(["Standard", "Com.", "Obs.", "Change"])
        self._model.horizontalHeaderItem(1).setToolTip("Comments")
        self._model.horizontalHeaderItem(2).setToolTip("Open observations")
        for items, counts, name in (
            (self._counts, comments, "comments"),
            (self._open_points, open_points, "open observations"),
        ):
            for key, item in items.items():
                count = counts[UUID(key)]
                item.setText(str(count) if count else "")
                item.setToolTip(f"{count} {name}" if count else "")
        self.view.setColumnHidden(1, not comments)
        self.view.setColumnHidden(2, not open_points)

    def show_changes(self, changes: dict[UUID, str], since: str) -> None:
        """What is different from the version before, beside each node."""
        for key, item in self._changes.items():
            text = changes.get(UUID(key), "")
            item.setText(text)
            item.setToolTip(f"{text} since {since}" if text else "")
        self.view.setColumnHidden(3, not changes)

    def select(self, node_id: UUID) -> None:
        key = str(node_id)
        if not self._index(key).isValid():
            self.search.clear()  # the node is hidden by the search
        index = self._index(key)
        self.view.setCurrentIndex(index)
        self.view.scrollTo(index)
        self._emit_selected()

    def _index(self, key: str) -> QModelIndex:
        return self._filter.mapFromSource(self._items[key].index())

    def _is_expanded(self, key: str) -> bool:
        return self.view.isExpanded(self._index(key))

    def _filter_changed(self, query: str) -> None:
        self._filter.set_query(query)
        if query.strip() and not self._rebuilding:
            self.view.expandAll()
        self._emit_selected()

    def _emit_selected(self) -> None:
        if not self._rebuilding:
            self.selected.emit(self.selected_id())
