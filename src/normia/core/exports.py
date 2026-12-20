"""Export of the whole standard to Markdown and Word. For PDF see pdf.py."""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt, RGBColor

from normia.core.annexes import choice_of
from normia.core.markup import Block, blocks
from normia.core.models import Article, Choice, NationalAnnex, Picture, Section, Standard
from normia.core.pictures import LINK, picture_bytes
from normia.core.word_writer import Rasterizer, WordWriter


@dataclass(frozen=True)
class ExportOptions:
    """The published text only, unless something is asked for."""

    rationale: bool = False
    annex: NationalAnnex | None = None  # put the choices of this country into the text


def heading_text(section: Section, gap: str = "\t") -> str:
    """The title of an annex contains its number already."""
    if not section.number or re.match(rf"annex\s+{section.number}\b", section.title, re.IGNORECASE):
        return section.title
    return f"{section.number}{gap}{section.title}"


def national_text(node: Section | Article, options: ExportOptions) -> tuple[str, str] | None:
    """Title and text of what the country says about this part."""
    if options.annex is None:
        return None
    choice = choice_of(options.annex, node.id)
    if choice is None or choice.choice is Choice.UNDECIDED:
        if not node.national_choice:
            return None
        return f"{options.annex.country}: not decided yet", ""
    return f"{options.annex.country}: {choice.choice}", choice.text


def cover(standard: Standard, options: ExportOptions) -> list[str]:
    details = [standard.version, f"Edition {standard.edition}" if standard.edition else ""]
    lines = [standard.code, standard.title, ", ".join(d for d in details if d)]
    if options.annex:
        name = options.annex.code or f"the national annex of {options.annex.country}"
        lines.append(f"With {name}")
    return [line for line in lines if line]


def is_caption(text: str) -> bool:
    return bool(re.match(r"(Table|Figure)\s[A-Z]?\.?\d+(?:[.-]\d+)*(:|\s+[A-Z])", text))


# --- Markdown ----------------------------------------------------------------------------

_ENDINGS = {"image/png": "png", "image/jpeg": "jpg", "image/svg+xml": "svg"}


def write_markdown(standard: Standard, path: Path, options: ExportOptions) -> int:
    """The pictures go into a folder beside the file. Returns the number of articles."""
    folder = path.with_name(f"{path.stem}_pictures")
    used: dict[str, Picture] = {}

    def with_files(text: str) -> str:
        def replace(match: re.Match) -> str:
            picture = standard.pictures.get(match[2])
            if picture is None:
                return "[Picture missing]"
            used[match[2]] = picture
            name = f"{folder.name}/{match[2]}.{_ENDINGS[picture.media_type]}"
            return f"![{match[1]}]({name.replace(' ', '%20')})"

        return LINK.sub(replace, text)

    lines = ["# " + " – ".join(cover(standard, options)[:2]), *cover(standard, options)[2:]]
    count = 0

    def add_national(node: Section | Article) -> None:
        found = national_text(node, options)
        if found:
            quoted = f"**{found[0]}**\n\n{found[1]}".rstrip().split("\n")
            lines.append("\n".join(f"> {line}".rstrip() for line in quoted))

    def add(section: Section, depth: int) -> None:
        nonlocal count
        lines.append(f"{'#' * min(depth + 1, 6)} {heading_text(section, ' ')}")
        add_national(section)
        for article in section.articles:
            count += 1
            number = f"({article.number}) " if article.number else ""
            title = f"**{article.title}** " if article.title else ""
            lines.append(f"{number}{title}{article.body}")
            if article.notes:
                lines.append(article.notes)
            add_national(article)
            if options.rationale and article.rationale:
                lines.append(f"*Rationale:* {article.rationale}")
        for part in section.sections:
            add(part, depth + 1)

    for section in standard.sections:
        add(section, 1)
    text = with_files("\n\n".join(lines)) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    if used:
        folder.mkdir(exist_ok=True)
        for key, picture in used.items():
            name = f"{key}.{_ENDINGS[picture.media_type]}"
            (folder / name).write_bytes(picture_bytes(picture))
    return count


# --- Word --------------------------------------------------------------------------------


class _WordExport:
    def __init__(self, standard: Standard, options: ExportOptions, rasterize: Rasterizer | None):
        self.standard = standard
        self.options = options
        self.writer = WordWriter(standard, rasterize)
        self.document = self.writer.document
        self._make_styles()
        bullet = self.document.styles["List Bullet"].element.find(f"{qn('w:pPr')}/{qn('w:numPr')}")
        self.bullet = bullet
        self.count = 0

    def _make_styles(self) -> None:
        section = self.document.sections[0]
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.left_margin = section.right_margin = Mm(22)
        section.top_margin = section.bottom_margin = Mm(22)
        styles = self.document.styles
        styles["Normal"].paragraph_format.space_after = Pt(6)
        for level in range(1, 7):
            style = styles[f"Heading {level}"]
            style.font.name = "Calibri"
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.font.size = Pt(max(15 - 1.5 * level, 10.5))
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for name in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                fonts.attrib.pop(qn(f"w:{name}"), None)
        for name, size, indent in (("Note", 9, 10), ("National", 10, 10), ("Rationale", 9, 10)):
            style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            style.base_style = styles["Normal"]
            style.font.size = Pt(size)
            style.paragraph_format.left_indent = Mm(indent)
        styles["Rationale"].font.italic = True
        shade = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:fill="E7EDF5"/>')
        styles["National"].element.get_or_add_pPr().append(shade)

    def write(self) -> None:
        for i, line in enumerate(cover(self.standard, self.options)):
            paragraph = self.document.add_paragraph()
            self.writer.write(paragraph, line, bold=i < 2)
            for run in paragraph.runs:
                run.font.size = Pt(16 if i < 2 else 11)
        self._contents()
        self._page_numbers()
        for section in self.standard.sections:
            self._section(section, 1)

    def _field(self, paragraph, instruction: str, shown: str) -> None:
        """Word fills these in by itself."""
        for kind in ("begin", None, "separate", "text", "end"):
            run = paragraph.add_run()
            if kind is None:
                element = OxmlElement("w:instrText")
                element.set(qn("xml:space"), "preserve")
                element.text = instruction
                run._r.append(element)
            elif kind == "text":
                run.text = shown
            else:
                element = OxmlElement("w:fldChar")
                element.set(qn("w:fldCharType"), kind)
                run._r.append(element)

    def _contents(self) -> None:
        style = self.document.styles.add_style("toc 1", WD_STYLE_TYPE.PARAGRAPH)
        paragraph = self.document.add_paragraph(style=style)
        shown = "To show the contents, click here with the right button and update the field."
        self._field(paragraph, r'TOC \o "1-4" \h \z \u', shown)
        paragraph.add_run().add_break()

    def _page_numbers(self) -> None:
        footer = self.document.sections[0].footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.add_run(f"{self.standard.code}    ".lstrip())
        self._field(footer, "PAGE", "1")

    def _section(self, section: Section, level: int) -> None:
        heading = self.document.add_paragraph(style=f"Heading {min(level, 6)}")
        self.writer.write(heading, heading_text(section))
        self._national(section)
        for article in section.articles:
            self._article(article)
        for part in section.sections:
            self._section(part, level + 1)

    def _article(self, article: Article) -> None:
        self.count += 1
        first = f"({article.number})\t" if article.number else ""
        if article.title:
            first += f"**{article.title}** "
        self._blocks(article.body, "Normal", first)
        self._blocks(article.notes, "Note")
        self._national(article)
        if self.options.rationale and article.rationale:
            self._blocks(article.rationale, "Rationale", "Rationale: ")

    def _national(self, node: Section | Article) -> None:
        found = national_text(node, self.options)
        if found:
            self._blocks(found[1], "National", f"**{found[0]}**" + ("  " if found[1] else ""))

    def _blocks(self, text: str, style: str, first: str = "") -> None:
        found = blocks(text)
        if first and (not found or found[0].kind != "paragraph"):
            found.insert(0, Block("paragraph", ""))
        for i, block in enumerate(found):
            if block.kind == "table":
                self._table(block)
            elif block.kind == "formula":
                self._formula(block)
            else:
                name = "List Bullet" if block.kind == "item" and style == "Normal" else style
                paragraph = self.document.add_paragraph(style=name)
                if block.kind == "item" and name != "List Bullet" and self.bullet is not None:
                    paragraph._p.get_or_add_pPr().append(deepcopy(self.bullet))
                if is_caption(block.text):
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    self.writer.write(paragraph, block.text, bold=True)
                else:
                    self.writer.write(paragraph, (first if not i else "") + block.text)

    def _formula(self, block: Block) -> None:
        """Formula and number in a table without lines, as committees do it."""
        table = self.document.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for cell, width in zip(table.rows[0].cells, (Mm(145), Mm(20)), strict=True):
            cell.width = width
        left, right = (cell.paragraphs[0] for cell in table.rows[0].cells)
        self.writer.formula(left, block.text)
        right.add_run(block.number)
        right.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    def _table(self, block: Block) -> None:
        columns = len(block.rows[0])
        table = self.document.add_table(rows=len(block.rows), cols=columns, style="Table Grid")
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        size = Pt(9 if columns <= 8 else 7 if columns <= 16 else 5)
        grid = [list(row.cells) for row in table.rows]
        for i, row in enumerate(block.rows):
            for j, cell in enumerate(row):
                if cell is None:
                    continue
                target = grid[i][j]
                if cell.across > 1 or cell.down > 1:
                    target = target.merge(grid[i + cell.down - 1][j + cell.across - 1])
                paragraph = target.paragraphs[0]
                paragraph.paragraph_format.space_after = Pt(0)
                self.writer.write(paragraph, cell.text, widest=Mm(165 // min(columns, 4)))
                for run in paragraph.runs:
                    run.font.size = size
        self.document.add_paragraph().paragraph_format.space_after = Pt(2)


def write_word(
    standard: Standard, path: Path, options: ExportOptions, rasterize: Rasterizer | None = None
) -> int:
    """Returns the number of articles."""
    export = _WordExport(standard, options, rasterize)
    export.write()
    export.document.save(str(path))
    return export.count
