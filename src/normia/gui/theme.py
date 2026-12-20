"""Colours and icons, light and dark."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ACCENT = "#2f6fb5"
LIGHT = {
    "window": "#f3f5f8", "base": "#ffffff", "raised": "#ffffff", "text": "#1d2733",
    "soft": "#5d6b7a", "line": "#d5dbe3", "accent": ACCENT, "hover": "#e4ecf6",
    "added": "#1b7a34", "removed": "#b3261e", "warning": "#b3261e",
}  # fmt: skip
DARK = {
    "window": "#1c2128", "base": "#22272f", "raised": "#2b313b", "text": "#dde3ea",
    "soft": "#97a3b1", "line": "#3a424e", "accent": "#5b9be0", "hover": "#323b48",
    "added": "#6fcf8a", "removed": "#ff8a80", "warning": "#ff8a80",
}  # fmt: skip

GREEN, YELLOW, RED, BLUE, GREY = "#3a9d4f", "#e0a800", "#d04545", "#3b7dcc", "#8a94a0"

_present = LIGHT


def colour(name: str) -> str:
    return _present[name]


def is_dark() -> bool:
    return _present is DARK


_STYLE = """
QToolBar { border: none; border-bottom: 1px solid %(line)s; padding: 4px; spacing: 2px; }
QToolBar QToolButton { padding: 4px 8px; border-radius: 5px; }
QToolBar QToolButton:hover { background: %(hover)s; }
QToolBar::separator { background: %(line)s; width: 1px; margin: 4px 6px; }
QMenuBar { border-bottom: 1px solid %(line)s; }
QTabWidget::pane { border: 1px solid %(line)s; border-radius: 4px; top: -1px; }
QTabBar::tab { padding: 6px 8px; border: none; border-bottom: 2px solid transparent;
               color: %(soft)s; }
QTabBar::tab:hover { color: %(text)s; }
QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; }
QTreeView, QTableView, QListView, QTextEdit, QPlainTextEdit, QLineEdit, QTreeWidget {
    border: 1px solid %(line)s; border-radius: 4px; }
QLineEdit { padding: 3px 5px; }
QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid %(accent)s; }
QTreeView::item { padding: 2px 0; }
QHeaderView::section { background: %(window)s; color: %(soft)s; border: none;
                       border-bottom: 1px solid %(line)s; padding: 4px 6px; }
QGroupBox { border: 1px solid %(line)s; border-radius: 6px; margin-top: 10px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: %(soft)s; }
QPushButton { padding: 5px 12px; border: 1px solid %(line)s; border-radius: 5px;
              background: %(raised)s; }
QPushButton:hover { background: %(hover)s; }
QPushButton:disabled { color: %(soft)s; }
QPushButton[main="true"] { background: %(accent)s; color: white; border: none; }
QPushButton[card="true"] { text-align: left; padding: 14px 16px; border-radius: 8px; }
QPushButton[link="true"] { border: none; background: transparent; text-align: left;
                           padding: 6px 8px; }
QPushButton[link="true"]:hover { background: %(hover)s; }
QLabel[soft="true"] { color: %(soft)s; }
QSplitter::handle:horizontal { background: transparent; border-left: 1px solid %(line)s;
                                margin: 0 3px; }
QSplitter::handle:hover { border-left: 2px solid %(accent)s; }
QStatusBar { border-top: 1px solid %(line)s; }
"""


def apply_theme(choice: str) -> None:
    """ "light", "dark" or "system"."""
    global _present
    app = QApplication.instance()
    if choice == "system":
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    else:
        dark = choice == "dark"
    _present = DARK if dark else LIGHT
    app.setStyle("Fusion")
    palette = QPalette()
    role, group = QPalette.ColorRole, QPalette.ColorGroup
    for target, name in (
        (role.Window, "window"), (role.WindowText, "text"), (role.Base, "base"),
        (role.AlternateBase, "window"), (role.Text, "text"), (role.Button, "raised"),
        (role.ButtonText, "text"), (role.ToolTipBase, "raised"), (role.ToolTipText, "text"),
        (role.PlaceholderText, "soft"), (role.Link, "accent"),
        (role.Mid, "line"), (role.Light, "raised"), (role.Dark, "line"),
    ):  # fmt: skip
        palette.setColor(target, QColor(_present[name]))
    palette.setColor(role.Highlight, QColor(ACCENT))  # dark enough for white text
    palette.setColor(role.HighlightedText, QColor("#ffffff"))
    for target in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(group.Disabled, target, QColor(_present["soft"]))
    app.setPalette(palette)
    app.setStyleSheet(_STYLE % _present)
    icon.cache_clear()


# --- icons -------------------------------------------------------------------------------

# Drawn for normia on a field of 24 x 24.
_ICONS = {
    "new": "M6 3h8l4 4v14H6z M14 3v4h4 M12 11v6 M9 14h6",
    "open": "M3 6h6l2 2h10v11H3z M3 11h18",
    "import": "M12 3v11 M8 10l4 4 4-4 M4 16v4h16v-4",
    "save": "M4 4h13l3 3v13H4z M8 4v5h8V4 M8 20v-6h8v6",
    "undo": "M8 5L4 9l4 4 M4 9h10a5 5 0 0 1 0 10h-3",
    "redo": "M16 5l4 4-4 4 M20 9H10a5 5 0 0 0 0 10h3",
    "back": "M19 12H5 M11 6l-6 6 6 6",
    "forward": "M5 12h14 M13 6l6 6-6 6",
    "article": "M5 5h14 M5 10h14 M5 15h8 M18 14v6 M15 17h6",
    "section": "M4 5h9 M4 10h16 M4 15h9 M18 14v6 M15 17h6",
    "subsection": "M4 5h9 M8 10h12 M8 15h5 M18 14v6 M15 17h6",
    "observation": "M4 5h16v11h-9l-4 4v-4H4z M12 8v5 M9.5 10.5h5",
    "comment": "M4 5h16v11h-9l-4 4v-4H4z M8 9h8 M8 12h5",
    "versions": "M7 7v10 M17 11a5 5 0 0 1-5 4H7 M7 3a2 2 0 1 0 .01 0 M7 17a2 2 0 1 0 .01 0"
    " M17 7a2 2 0 1 0 .01 0",
    "country": "M12 3a9 9 0 1 0 .01 0 M3 12h18 M12 3c-5 5-5 13 0 18 M12 3c5 5 5 13 0 18",
    "overview": "M4 6l2 2 3-4 M4 13l2 2 3-4 M4 20l2 2 3-4 M13 6h8 M13 13h8 M13 20h8",
    "edit": "M4 20l1-5L16 4l4 4L9 19z M13 7l4 4",
    "preview": "M2 12c5-8 15-8 20 0-5 8-15 8-20 0z M12 9a3 3 0 1 0 .01 0",
    "picture": "M3 5h18v14H3z M3 16l5-5 4 4 3-3 6 5 M16 8a1 1 0 1 0 .01 0",
    "done": "M4 12l5 6L20 6",
}


def _draw(svg: str, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


@lru_cache(maxsize=200)
def icon(name: str, tint: str = "") -> QIcon:
    result = QIcon()
    for mode, colour_of in (
        (QIcon.Mode.Normal, tint or _present["text"]),
        (QIcon.Mode.Disabled, _present["line"]),
    ):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{_ICONS[name]}" fill="none" stroke="{colour_of}" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        for size in (16, 20, 24, 32, 48):
            result.addPixmap(_draw(svg, size), mode)
    return result


@lru_cache(maxsize=50)
def dot(colour_of: str) -> QIcon:
    """Shows a state. The name of the state is always written beside it."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
        f'<circle cx="6" cy="6" r="4.6" fill="{colour_of}"/></svg>'
    )
    result = QIcon()
    for size in (12, 24):
        result.addPixmap(_draw(svg, size))
    return result


def app_icon() -> QIcon:
    """A page with numbered paragraphs, one of them marked."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        f'<rect x="4" y="4" width="56" height="56" rx="12" fill="{ACCENT}"/>'
        '<rect x="15" y="12" width="34" height="40" rx="3" fill="#ffffff"/>'
        '<path d="M20 21h3 M27 21h17 M20 41h3 M27 41h11" stroke="#8fa6bf" stroke-width="3.4" '
        'stroke-linecap="round"/>'
        '<path d="M20 31h3 M27 31h17" stroke="#e0a800" stroke-width="4.4" '
        'stroke-linecap="round"/></svg>'
    )
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(_draw(svg, size))
    return result
