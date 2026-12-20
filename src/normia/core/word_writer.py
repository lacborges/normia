"""Writes texts with formulas and pictures into Word documents."""

from __future__ import annotations

import io
import re
from collections.abc import Callable

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Mm, Pt, RGBColor

from normia.core.formulas import FormulaError
from normia.core.markup import INDEX, INLINE, SIMPLE
from normia.core.models import Picture, Standard
from normia.core.pictures import LINK, picture_bytes
from normia.core.word_math import word_formula

# Word cannot show SVG drawings everywhere. The window gives a function that turns them into PNG.
Rasterizer = Callable[[Picture], bytes]

ADDED, REMOVED = RGBColor(0x1B, 0x5E, 0xB8), RGBColor(0xB3, 0x26, 0x1E)


class WordWriter:
    def __init__(self, standard: Standard, rasterize: Rasterizer | None):
        self.standard = standard
        self.rasterize = rasterize
        self.document = Document()
        self.document.styles["Normal"].font.name = "Calibri"
        self.document.styles["Normal"].font.size = Pt(10)

    def landscape(self) -> None:
        section = self.document.sections[0]
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = Mm(297), Mm(210)
        section.left_margin = section.right_margin = Mm(15)
        section.top_margin = section.bottom_margin = Mm(15)

    def title(self, title: str, remark: str) -> None:
        self.document.add_heading(title, 0)
        name = " – ".join(p for p in (self.standard.code, self.standard.title) if p)
        self.write(self.document.add_paragraph(), name, bold=True)
        if self.standard.edition:
            self.document.add_paragraph(f"Edition: {self.standard.edition}")
        self.document.add_paragraph(remark)

    # --- text ---

    def write(self, paragraph, text: str, bold: bool = False, mark: str = "", widest: int = 0):
        """Text with formulas and pictures. ``mark`` is "added" or "removed"."""
        at = 0
        for match in INLINE.finditer(text):
            self._run(paragraph, text[at : match.start()], bold, mark)
            at = match.end()
            if match["picture"]:
                self._picture(paragraph, match["picture"], mark, widest)
            elif match["bold"]:
                self._run(paragraph, match["bold"], True, mark)
            else:
                self._formula(paragraph, match["display"] or match["formula"], bold, mark)
        self._run(paragraph, text[at:], bold, mark)

    def _run(self, paragraph, text: str, bold: bool, mark: str):
        if not text:
            return None
        run = paragraph.add_run(text)
        run.bold = bold or None
        if mark == "added":
            run.font.underline = True
            run.font.color.rgb = ADDED
        elif mark == "removed":
            run.font.strike = True
            run.font.color.rgb = REMOVED
        return run

    def _formula(self, paragraph, latex: str, bold: bool, mark: str) -> None:
        simple = SIMPLE.fullmatch(re.sub(r"\\mathrm\{(\w+)\}", r"\1", latex.strip()))
        if simple:
            base = self._run(paragraph, simple[1], bold, mark)
            if base is not None and re.fullmatch(r"[^\W\d_]{1,2}", simple[1]):
                base.italic = True
            for kind, index in INDEX.findall(simple[2]):
                run = self._run(paragraph, index, bold, mark)
                if run is not None:
                    run.font.subscript = kind == "_"
                    run.font.superscript = kind == "^"
            return
        try:
            element = word_formula(latex)
        except FormulaError:
            self._run(paragraph, f"${latex}$", bold, mark)
            return
        # Word formulas cannot be underlined or struck out, so brackets show the change.
        self._run(paragraph, "[" if mark else "", bold, mark)
        paragraph._p.append(element)
        self._run(paragraph, "]" if mark else "", bold, mark)

    def formula(self, paragraph, latex: str) -> None:
        """A formula that is alone on its line."""
        try:
            paragraph._p.append(word_formula(latex))
        except FormulaError:
            self._run(paragraph, f"${latex}$", False, "")

    def _picture(self, paragraph, link: str, mark: str, widest: int) -> None:
        picture = self.standard.pictures.get(LINK.fullmatch(link)[2])
        if picture is None:
            self._run(paragraph, "[Picture missing]", False, mark)
            return
        data = None
        if picture.media_type != "image/svg+xml":
            data = picture_bytes(picture)
        elif self.rasterize:
            data = self.rasterize(picture)
        if not data:
            self._run(paragraph, "[Drawing not shown]", False, mark)
            return
        width = Emu((picture.width or 400) * 9525)
        paragraph.add_run().add_picture(io.BytesIO(data), width=min(width, widest or Mm(160)))
        if mark:
            self._run(paragraph, f" [{mark}]", False, mark)

    def paragraphs(self, container, text: str, first=None, widest: int = 0) -> None:
        for i, part in enumerate(re.split(r"\n\s*\n", text.strip())):
            paragraph = first if first is not None and not i else container.add_paragraph()
            self.write(paragraph, part, widest=widest)


def add_table(document, titles: list[str], widths: list):
    table = document.add_table(rows=1, cols=len(titles), style="Table Grid")
    table.autofit = False
    for cell, title, width in zip(table.rows[0].cells, titles, widths, strict=True):
        cell.width = width
        cell.paragraphs[0].add_run(title).bold = True
        shade = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:fill="E7EDF5"/>')
        cell._tc.get_or_add_tcPr().append(shade)
    repeat = table.rows[0]._tr.get_or_add_trPr()
    repeat.append(repeat.makeelement(qn("w:tblHeader"), {}))
    return table


def add_row(table, widths: list):
    cells = table.add_row().cells
    for cell, width in zip(cells, widths, strict=True):
        cell.width = width
    return cells
