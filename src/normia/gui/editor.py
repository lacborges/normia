"""Editor pane: one form per kind of node, writing straight into the model."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from normia.core.models import Article, Node, Section, Standard
from normia.core.outline import Entry, reference


class _Form(QWidget):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.node: Node | None = None
        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        font = self.heading.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.heading.setFont(font)
        self.fields: dict[str, QLineEdit | QPlainTextEdit] = {}

    def line(self, name: str, placeholder: str = "") -> QLineEdit:
        widget = QLineEdit(placeholderText=placeholder)
        widget.textEdited.connect(lambda text: self._write(name, text))
        self.fields[name] = widget
        return widget

    def text(self, name: str, placeholder: str = "") -> QPlainTextEdit:
        widget = QPlainTextEdit(placeholderText=placeholder, tabChangesFocus=True)
        widget.textChanged.connect(lambda: self._write(name, widget.toPlainText()))
        self.fields[name] = widget
        return widget

    def show_entry(self, entry: Entry) -> None:
        self.node = None  # filling the widgets is not an edit
        for name, widget in self.fields.items():
            value = getattr(entry.node, name)
            text = ", ".join(value) if isinstance(value, list) else value
            if isinstance(widget, QPlainTextEdit):
                widget.setPlainText(text)
            else:
                widget.setText(text)
        self.node = entry.node
        self.show_heading(entry)

    def show_heading(self, entry: Entry) -> None:
        self.heading.setText(reference(entry) or "No number")

    def _write(self, name: str, text: str) -> None:
        if self.node is None:
            return
        value = text.split(",") if name == "tags" else text
        setattr(self.node, name, value)
        self.edited.emit()


class StandardForm(_Form):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QFormLayout(self)
        layout.addRow(self.heading)
        layout.addRow("Code", self.line("code", "EN 1234-1"))
        layout.addRow("Title", self.line("title"))
        layout.addRow("Edition", self.line("edition", "2026"))
        layout.addRow("Language", self.line("language", "en"))


class SectionForm(_Form):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QFormLayout(self)
        layout.addRow(self.heading)
        layout.addRow("Number", self.line("number", "8.2.1"))
        layout.addRow("Title", self.line("title"))


class ArticleForm(_Form):
    def __init__(self, parent=None):
        super().__init__(parent)
        text = QGroupBox("Published text")
        form = QFormLayout(text)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Number", self.line("number", "3"))
        form.addRow("Title", self.line("title", "Optional"))
        body = self.text("body", "Write here. Formulas stand between $ signs, see the buttons")
        form.addRow("", self._helpers(body))
        form.addRow("Text", body)
        form.addRow("Notes", self.text("notes", "Notes published with this paragraph"))

        inspector = QGroupBox("For drafters, not published")
        details = QFormLayout(inspector)
        details.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        details.addRow("Tags", self.line("tags", "Separated by commas"))
        details.addRow("Rationale", self.text("rationale", "Why the paragraph says this, sources"))

        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(text)
        splitter.addWidget(inspector)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(splitter, 1)

    def _helpers(self, body: QPlainTextEdit) -> QWidget:
        """Buttons for what is hard to type."""
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)

        def insert(before: str, after: str = "") -> None:
            """Put the selected text between the two parts, or the cursor."""
            cursor = body.textCursor()
            chosen = cursor.selectedText()
            cursor.insertText(before + chosen + after)
            if not chosen:
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, len(after)
                )
                body.setTextCursor(cursor)
            body.setFocus()

        for text, tip, parts in (
            ("xₐ", "Symbol with an index", ("$", "_{}$")),
            ("x²", "Symbol with an exponent", ("$", "^{}$")),
            ("a/b", "Fraction", (r"$\frac{", "}{}$")),
            ("√", "Root", (r"$\sqrt{", "}$")),
            ("(1)", "Numbered formula on its own line", ("\n\n$$", "$$ (1)\n\n")),
            ("•", "List item", ("\n- ", "")),
            ("B", "Bold", ("**", "**")),
        ):
            button = QToolButton(text=text, toolTip=tip, autoRaise=True)
            button.clicked.connect(lambda _=False, p=parts: insert(*p))
            layout.addWidget(button)
        symbols = QToolButton(text="αβγ ≤", toolTip="Symbols", autoRaise=True)
        symbols.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(symbols)
        for name, characters in (
            ("Small Greek letters", "αβγδεζηθικλμνξπρστφχψω"),
            ("Capital Greek letters", "ΓΔΘΛΞΠΣΦΨΩ"),
            ("Signs", "≤≥≠≈±×·°∞→√∑∫∅′″–—"),
        ):
            part = menu.addMenu(name)
            for character in characters:
                part.addAction(character, lambda c=character: insert(c))
        symbols.setMenu(menu)
        layout.addWidget(symbols)
        layout.addStretch()
        return bar


class Editor(QStackedWidget):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._empty = QLabel("Nothing matches the search", alignment=Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self._empty)
        self.forms = {Standard: StandardForm(), Section: SectionForm(), Article: ArticleForm()}
        for form in self.forms.values():
            form.edited.connect(self.edited)
            self.addWidget(form)

    def show_entry(self, entry: Entry | None) -> None:
        for form in self.forms.values():
            form.node = None
        if entry is None:
            self.setCurrentWidget(self._empty)
            return
        form = self.forms[type(entry.node)]
        form.show_entry(entry)
        self.setCurrentWidget(form)

    def refresh_heading(self, entry: Entry) -> None:
        self.forms[type(entry.node)].show_heading(entry)
