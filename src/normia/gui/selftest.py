"""Checks that an installed normia has everything it needs. Used by the installer builds."""

from __future__ import annotations

import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication

from normia.core import storage
from normia.core.exports import ExportOptions, write_markdown, write_word
from normia.core.importing.draft import import_draft
from normia.core.importing.pdf_table import read_tables
from normia.core.models import Article, Section, Standard
from normia.core.pdf import write_pdf
from normia.gui.main_window import MainWindow
from normia.gui.manual import ManualWindow
from normia.gui.richtext import picture_png

BODY = (
    "Roofs carry snow, $\\dot{ε}$ ≤ 5:\n\n$$s=\\frac{a}{b}$$ (1)\n\n"
    "| Roof | Slope |\n| --- | --- |\n| Tiles | 20 |"
)


def run_self_test(folder: Path) -> int:
    """Writes "result.txt" into the folder, because a Windows program has no console."""
    folder.mkdir(parents=True, exist_ok=True)
    try:
        standard = Standard(
            code="prEN 99999-1",
            title="Self-test",
            sections=[
                Section(number="1", title="Scope", articles=[Article(number="1", body=BODY)])
            ],
        )
        storage.save(standard, folder / "test.json")
        options = ExportOptions()
        write_word(standard, folder / "test.docx", options, picture_png)
        write_pdf(standard, folder / "test.pdf", options, picture_png)
        write_markdown(standard, folder / "test.md", options)
        again = import_draft(folder / "test.docx").standard
        if again.sections[0].articles[0].number != "1":
            raise RuntimeError("the Word file was not read correctly")
        read_tables(folder / "test.pdf", 8)  # has no such table, but must be readable
        window = MainWindow()
        window.show()
        if not window.open_path(folder / "test.json"):
            raise RuntimeError("the document could not be opened")
        window.tree.select(standard.sections[0].articles[0].id)
        window.centre.setCurrentWidget(window.preview)
        QApplication.processEvents()
        if not window.grab().save(str(folder / "window.png")):
            raise RuntimeError("the window could not be drawn")
        if not ManualWindow(window).headings():
            raise RuntimeError("the user manual is missing")
        window.close()
        result = "OK"
    except Exception:
        result = traceback.format_exc()
    (folder / "result.txt").write_text(result + "\n", encoding="utf-8")
    return 0 if result == "OK" else 1
