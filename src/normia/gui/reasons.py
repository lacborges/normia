"""Choose why a part of the text was changed."""

from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from normia.core.drafting import Reasons
from normia.core.markup import plain_text


class ReasonsDialog(QDialog):
    def __init__(self, reasons: Reasons, place: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Why was {place} changed?")
        self.resize(760, 460)
        self.list = QListWidget(wordWrap=True)
        for kind, items, chosen in (
            ("comment", reasons.comments, True),
            ("observation", reasons.observations, True),
            ("comment", reasons.possible_comments, False),
            ("observation", reasons.possible_observations, False),
        ):
            for item in items:
                state = item.decision if kind == "comment" else item.state
                name = (
                    f"Comment {item.label}" if kind == "comment" else f"Observation ({item.kind})"
                )
                text = " ".join(plain_text(item.text).split())[:220]
                row = QListWidgetItem(f"{name}, {state}: {text}")
                row.setData(Qt.ItemDataRole.UserRole, (kind, str(item.id)))
                row.setCheckState(Qt.CheckState.Checked if chosen else Qt.CheckState.Unchecked)
                self.list.addItem(row)
        self.note = QLineEdit(reasons.note, placeholderText="Another reason, in a few words")
        hint = QLabel(
            "Tick the comments and observations that led to this change. The list contains those "
            "on the same paragraph in the version before, the accepted ones first."
            if self.list.count()
            else "There are no comments or observations on this paragraph in the version before.",
            wordWrap=True,
        )
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form = QFormLayout()
        form.addRow("Note", self.note)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.list, 1)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def chosen(self, kind: str) -> list[UUID]:
        result = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            found, key = item.data(Qt.ItemDataRole.UserRole)
            if found == kind and item.checkState() == Qt.CheckState.Checked:
                result.append(UUID(key))
        return result
