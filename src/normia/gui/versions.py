"""Earlier drafts of the selected paragraph, with the changes from one to the next."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QTextBrowser

from normia.core.baselines import differences, separate, versions
from normia.core.models import Standard
from normia.core.outline import Entry

STYLE = {
    "same": "",
    "added": "color:#1b7a34; text-decoration:underline",
    "removed": "color:#b3261e; text-decoration:line-through",
}


def _html(text: str) -> str:
    return escape(text).replace("\n", "<br>")


class VersionsPanel(QTextBrowser):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._separate)
        self._standard = Standard()
        self._entry: Entry | None = None

    def show_entry(self, standard: Standard, entry: Entry | None) -> None:
        self._standard, self._entry = standard, entry
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        if self._entry is None or self._entry.parent is None:
            self.setHtml("<p>Select a section or an article to see its earlier drafts.</p>")
            return
        found = versions(self._standard, self._entry.node.id)
        if len(found) == 1:
            self.setHtml("<p>This text was not found in an earlier draft.</p>")
            return
        parts = [
            f'<p>Changes from the draft before: <span style="{STYLE["added"]}">added</span>, '
            f'<span style="{STYLE["removed"]}">removed</span></p>'
        ]
        for position, version in enumerate(found):
            parts.append(f"<h4>{_html(version.title)}<br>{_html(version.quoted)}</h4>")
            if position:
                parts.append(f'<p><a href="separate:{position}">Not the same paragraph</a></p>')
            if position + 1 < len(found):
                pieces = differences(found[position + 1].text, version.text)
                changed = any(kind != "same" for kind, _ in pieces)
                if not changed:
                    parts.append("<p><i>No change</i></p>")
                text = "".join(
                    f'<span style="{STYLE[kind]}">{_html(piece)}</span>' for kind, piece in pieces
                )
            else:
                text = _html(version.text)
            parts.append(f"<p>{text}</p><hr>")
        self.setHtml("".join(parts))

    def _separate(self, link: QUrl) -> None:
        if self._entry is None or link.scheme() != "separate":
            return
        found = versions(self._standard, self._entry.node.id)
        position = int(link.path())
        if position < len(found):
            separate(self._standard, self._entry.node.id, found[position].baseline_id)
            self.edited.emit()
            self.refresh()
