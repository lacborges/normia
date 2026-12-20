"""Choose what to export and how."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

from normia.core.exports import ExportOptions
from normia.core.models import Standard

FORMATS = {
    "Word": ".docx",
    "PDF": ".pdf",
    "Markdown": ".md",
}


class ExportDialog(QDialog):
    def __init__(self, standard: Standard, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export the standard")
        self._annexes = standard.national_annexes
        self.format = QComboBox()
        self.format.addItems(list(FORMATS))
        self.country = QComboBox()
        self.country.addItems(["None", *(annex.country for annex in self._annexes)])
        self.country.setEnabled(bool(self._annexes))
        self.rationale = QCheckBox("Add the rationale, for drafters only")
        hint = QLabel(
            "Only the published text is exported. Comments, observations and tags are never part "
            "of it.",
            wordWrap=True,
        )
        hint.setProperty("soft", True)
        form = QFormLayout()
        form.addRow("Format", self.format)
        form.addRow("With the national annex of", self.country)
        form.addRow("", self.rationale)
        standard_button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard_button.Ok | standard_button.Cancel)
        ok = buttons.button(standard_button.Ok)
        ok.setText("Export…")
        ok.setProperty("main", True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def options(self) -> ExportOptions:
        index = self.country.currentIndex()
        annex = self._annexes[index - 1] if index > 0 else None
        return ExportOptions(rationale=self.rationale.isChecked(), annex=annex)

    def ending(self) -> str:
        return FORMATS[self.format.currentText()]
