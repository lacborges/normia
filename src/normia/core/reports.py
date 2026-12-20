"""Word reports: draft of a corrigendum or amendment, and lists of observations."""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from difflib import SequenceMatcher
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Mm, Pt, RGBColor

from normia.core.baselines import differences
from normia.core.formulas import FormulaError
from normia.core.markup import INDEX, INLINE, SIMPLE, plain_text
from normia.core.models import (
    Article,
    Observation,
    Picture,
    Proposal,
    Purpose,
    Section,
    Standard,
    State,
)
from normia.core.observations import (
    ACTIVE,
    in_reading_order,
    is_outdated,
    target_article,
)
from normia.core.outline import Entry, reference
from normia.core.pictures import LINK, picture_bytes
from normia.core.word_math import word_formula

# Word cannot show SVG drawings everywhere. The window gives a function that turns them into PNG.
Rasterizer = Callable[[Picture], bytes]

SHORT = 600  # characters: shorter texts are given completely
OMITTED = "[…]"
ADDED, REMOVED = RGBColor(0x1B, 0x5E, 0xB8), RGBColor(0xB3, 0x26, 0x1E)


class _Writer:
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


# --- corrigendum and amendment -----------------------------------------------------------


def _blocks(text: str) -> list[str]:
    """Paragraphs, list items and rows of tables."""
    lines = text.split("\n")
    return [line for line in lines if line.strip() and not re.fullmatch(r"[|\s-]+", line)]


def _readable(block: str) -> str:
    """The row of a table as normal text."""
    if not block.startswith("|"):
        return block
    cells = [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", block)[1:-1]]
    return "  |  ".join(c.replace("<br>", " ") for c in cells if c and c != "^^")


def changed_passages(old: str, new: str) -> tuple[list[str], list[str]]:
    """The old and the new text. In long texts, parts without a change are left out."""
    first, second = _blocks(old), _blocks(new)
    if max(len(old), len(new)) <= SHORT:
        return first, second
    before: list[str] = []
    after: list[str] = []
    for kind, a, b, c, d in SequenceMatcher(None, first, second, autojunk=False).get_opcodes():
        if kind == "equal":
            before.append(OMITTED)
            after.append(OMITTED)
        else:
            before += first[a:b]
            after += second[c:d]
    return before, after


def _sides(proposal: Proposal) -> tuple[str, str]:
    passages = [
        changed_passages(old, new)
        for old, new in ((proposal.old_body, proposal.body), (proposal.old_notes, proposal.notes))
        if old != new
    ]
    return tuple(
        "\n".join(_readable(block) for side in passages for block in side[i]) for i in (0, 1)
    )


def write_changes(
    standard: Standard,
    purpose: Purpose,
    path: Path,
    date: str,
    rasterize: Rasterizer | None = None,
) -> int:
    """Draft of a corrigendum or an amendment. Returns the number of changes in it."""
    chosen = [
        o
        for o in standard.observations
        if o.purpose is purpose and (o.state in ACTIVE or (o.proposal and o.state is State.SETTLED))
    ]
    ordered = in_reading_order(standard, chosen)
    changes = [(entry, o) for entry, o in ordered if o.proposal]
    others = [(entry, o) for entry, o in ordered if not o.proposal]

    writer = _Writer(standard, rasterize)
    writer.landscape()
    writer.title(
        f"Draft {purpose.value}",
        f"Working document of {date}, not a published text. Removed words are struck out, added "
        "words are underlined, and changed formulas are in square brackets. "
        f"{OMITTED} stands for text without a change.",
    )
    if changes:
        widths = [Mm(22), Mm(90), Mm(90), Mm(65)]
        table = _table(writer.document, ["Place", "Old text", "New text", "Reason"], widths)
        for entry, observation in changes:
            cells = _row(table, widths)
            writer.write(cells[0].paragraphs[0], reference(entry), bold=True)
            cells[0].add_paragraph(observation.state.value)
            old, new = _sides(observation.proposal)
            pieces = differences(old, new)
            for cell, own, side in ((cells[1], "removed", old), (cells[2], "added", new)):
                paragraph = cell.paragraphs[0]
                if not side:
                    paragraph.add_run("(nothing)").italic = True
                for kind, piece in pieces:
                    if kind in ("same", own):
                        shown = "" if kind == "same" else own
                        writer.write(paragraph, piece, mark=shown, widest=Mm(80))
            writer.paragraphs(cells[3], observation.text or "–", cells[3].paragraphs[0], Mm(55))
            if is_outdated(observation, target_article(standard, observation)):
                note = "The text was changed after this proposal was written. Please check it."
                cells[3].add_paragraph().add_run(note).bold = True
    else:
        writer.document.add_paragraph("There is no proposed text yet.")
    if others:
        writer.document.add_heading("Still without a proposed text", 1)
        for entry, observation in others:
            _item(writer, entry, observation)
    writer.document.save(str(path))
    return len(changes)


def _table(document, titles: list[str], widths: list):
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


def _row(table, widths: list):
    cells = table.add_row().cells
    for cell, width in zip(cells, widths, strict=True):
        cell.width = width
    return cells


# --- lists -------------------------------------------------------------------------------


def _item(writer: _Writer, entry: Entry, observation: Observation) -> None:
    place = reference(entry) if entry.parent else "Whole document"
    head = writer.document.add_paragraph()
    head.paragraph_format.space_before = Pt(8)
    head.paragraph_format.keep_with_next = True
    writer.write(head, place, bold=True)
    details = [observation.kind, observation.state, observation.author, observation.date]
    head.add_run("   " + ", ".join(d for d in details if d)).italic = True
    writer.paragraphs(writer.document, observation.text or "–")
    if observation.source:
        writer.document.add_paragraph().add_run(f"Source: {observation.source}").italic = True
    if observation.proposal:
        paragraph = writer.document.add_paragraph()
        paragraph.add_run("Proposed change: ").bold = True
        for kind, piece in differences(*_sides(observation.proposal)):
            writer.write(paragraph, piece, mark="" if kind == "same" else kind)


def _chapter(standard: Standard, entry: Entry) -> str:
    """The main clause that contains the entry."""
    for section in standard.sections:
        stack: list[Section | Article] = [section]
        while stack:
            node = stack.pop()
            if node.id == entry.node.id:
                return plain_text(f"{section.number}  {section.title}".strip())
            if isinstance(node, Section):
                stack += [*node.sections, *node.articles]
    return "Whole document"


def write_list(
    standard: Standard,
    purpose: Purpose | None,
    path: Path,
    date: str,
    rasterize: Rasterizer | None = None,
) -> int:
    """Open observations by main clause, for one purpose or for all. Returns their number."""
    chosen = [
        o
        for o in standard.observations
        if o.state in ACTIVE and (purpose is None or o.purpose is purpose)
    ]
    writer = _Writer(standard, rasterize)
    what = f"Open points for the {purpose.value}" if purpose else "Open observations"
    writer.title(what, f"State of {date}. {len(chosen)} points.")
    chapter = ""
    for entry, observation in in_reading_order(standard, chosen):
        current = _chapter(standard, entry)
        if current != chapter:
            chapter = current
            writer.document.add_heading(chapter, 1)
        _item(writer, entry, observation)
    writer.document.save(str(path))
    return len(chosen)
