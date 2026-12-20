"""Keeps the three parts of the window free to change their width."""

from __future__ import annotations

from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QWidget

NARROW = 40


def allow_narrow(panel: QWidget) -> None:
    """Long texts of buttons and lists must not decide how narrow a panel can be.

    Otherwise the panels beside it cannot grow. The text of a button stays in its tooltip.
    """
    for kind in (QAbstractButton, QComboBox, QLabel, QLineEdit):
        for widget in panel.findChildren(kind):
            # A width set on purpose stays, and so do the small buttons inside other widgets.
            if widget.minimumWidth() == 0 and widget.sizeHint().width() > NARROW:
                widget.setMinimumWidth(NARROW)
