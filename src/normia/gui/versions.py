"""Earlier drafts of the selected paragraph, with the changes from one to the next."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal

from normia.core.baselines import differences, separate, versions
from normia.core.markup import inline_html
from normia.core.models import Picture, Standard
from normia.core.outline import Entry
from normia.gui.richtext import RichText

COLOUR = {"same": "", "added": "#1b7a34", "removed": "#b3261e"}
STYLE = {
    "same": "",
    "added": f"color:{COLOUR['added']}; text-decoration:underline",
    "removed": f"color:{COLOUR['removed']}; text-decoration:line-through",
}


def changes_html(old: str, new: str, pictures: dict[str, Picture], widest: int) -> str:
    """The new text with the words that were added and removed."""
    return "".join(
        f'<span style="{STYLE[kind]}">{inline_html(piece, pictures, widest, COLOUR[kind])}</span>'
        for kind, piece in differences(old, new)
    )


class VersionsPanel(RichText):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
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

        def _html(text: str) -> str:
            return inline_html(text, self._standard.pictures, self.widest())

        parts = [
            f'<p>Changes from the draft before: <span style="{STYLE["added"]}">added</span>, '
            f'<span style="{STYLE["removed"]}">removed</span></p>'
        ]
        for position, version in enumerate(found):
            parts.append(f"<h4>{_html(version.title)}<br>{_html(version.quoted)}</h4>")
            if position:
                parts.append(f'<p><a href="separate:{position}">Not the same paragraph</a></p>')
            if position + 1 < len(found):
                before = found[position + 1].text
                if before == version.text:
                    parts.append("<p><i>No change</i></p>")
                text = changes_html(before, version.text, self._standard.pictures, self.widest())
            else:
                text = _html(version.text)
            parts.append(f"<p>{text}</p><hr>")
        self.show_html("".join(parts), self._standard.pictures)

    def _separate(self, link: QUrl) -> None:
        if self._entry is None or link.scheme() != "separate":
            return
        found = versions(self._standard, self._entry.node.id)
        position = int(link.path())
        if position < len(found):
            separate(self._standard, self._entry.node.id, found[position].baseline_id)
            self.edited.emit()
            self.refresh()
