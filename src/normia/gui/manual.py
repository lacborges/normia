"""The user manual, opened with F1. It is a Markdown file shipped inside the package."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QImage, QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

WIDEST_PICTURE = 860


def manual_path() -> Path:
    return Path(str(files("normia") / "manual" / "manual.md"))


class _Browser(QTextBrowser):
    """Shows the pictures of the manual no wider than the page."""

    def __init__(self, folder: Path, parent=None):
        super().__init__(parent)
        self._folder = folder
        self.setOpenExternalLinks(True)

    def loadResource(self, kind: int, url: QUrl):
        if kind == QTextDocument.ResourceType.ImageResource.value:
            image = QImage(str(self._folder / url.fileName()))
            if not image.isNull():
                if image.width() > WIDEST_PICTURE:
                    image = image.scaledToWidth(
                        WIDEST_PICTURE, Qt.TransformationMode.SmoothTransformation
                    )
                return image
        return super().loadResource(kind, url)


class ManualWindow(QWidget):
    """Contents on the left, the manual on the right, a search field above."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("normia user manual")
        self.resize(1200, 800)
        path = manual_path()
        self.browser = _Browser(path.parent)
        self.browser.setMarkdown(path.read_text(encoding="utf-8"))

        self.search = QLineEdit(placeholderText="Search in the manual", clearButtonEnabled=True)
        self.search.returnPressed.connect(self.find_next)
        QShortcut(QKeySequence.StandardKey.Find, self, self.search.setFocus)
        QShortcut(QKeySequence.StandardKey.FindNext, self, self.find_next)

        self.contents = QTreeWidget(headerHidden=True)
        self.contents.itemClicked.connect(lambda item, _: self.go_to(item))
        self._fill_contents()

        splitter = QSplitter(childrenCollapsible=False)
        splitter.addWidget(self.contents)
        splitter.addWidget(self.browser)
        splitter.setSizes([280, 920])
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.search)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter, 1)

    def _fill_contents(self) -> None:
        chapter = None
        block = self.browser.document().begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            if level in (2, 3):
                item = QTreeWidgetItem([block.text()])
                item.setData(0, Qt.ItemDataRole.UserRole, block.position())
                if level == 2 or chapter is None:
                    self.contents.addTopLevelItem(item)
                    chapter = item
                else:
                    chapter.addChild(item)
            block = block.next()

    def headings(self) -> list[str]:
        found = []
        for index in range(self.contents.topLevelItemCount()):
            chapter = self.contents.topLevelItem(index)
            found.append(chapter.text(0))
            found += [chapter.child(i).text(0) for i in range(chapter.childCount())]
        return found

    def go_to(self, item: QTreeWidgetItem) -> None:
        document = self.browser.document()
        block = document.findBlock(item.data(0, Qt.ItemDataRole.UserRole))
        self.browser.setTextCursor(QTextCursor(block))
        top = document.documentLayout().blockBoundingRect(block).top()
        self.browser.verticalScrollBar().setValue(int(top))

    def find_next(self) -> bool:
        text = self.search.text().strip()
        if not text:
            return False
        if self.browser.find(text):
            return True
        self.browser.moveCursor(QTextCursor.MoveOperation.Start)  # go round once
        return self.browser.find(text)
