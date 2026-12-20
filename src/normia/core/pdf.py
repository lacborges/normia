"""Export of the whole standard to PDF."""

from __future__ import annotations

import io
import re
from functools import lru_cache
from html import escape
from pathlib import Path

import ziafont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable, Image
from reportlab.platypus.tableofcontents import TableOfContents

from normia.core.exports import ExportOptions, cover, heading_text, is_caption, national_text
from normia.core.formulas import DrawnFormula, FormulaError, draw_formula
from normia.core.markup import INDEX, INLINE, SIMPLE, Block, blocks, plain_text
from normia.core.models import Article, Section, Standard
from normia.core.pictures import LINK, picture_bytes
from normia.core.word_writer import Rasterizer

FONT, OTHER = "NormiaSans", "NormiaOther"
MARGIN = 20 * mm
WIDTH = A4[0] - 2 * MARGIN
HEIGHT = A4[1] - 2 * MARGIN - 8 * mm
# An invisible picture that keeps the place of a formula in a line of text.
_EMPTY = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8A"
    "AAAASUVORK5CYII="
)


@lru_cache(maxsize=1)
def _load_fonts() -> frozenset[int]:
    """Returns the characters of the main font. The others come from a second font."""
    folder = Path(__file__).parent.parent / "fonts"
    names = {"": "Regular", "-Bold": "Bold", "-Italic": "Italic", "-BoldItalic": "BoldItalic"}
    for ending, file in names.items():
        pdfmetrics.registerFont(TTFont(FONT + ending, str(folder / f"LiberationSans-{file}.ttf")))
    pdfmetrics.registerFontFamily(
        FONT, FONT, f"{FONT}-Bold", f"{FONT}-Italic", f"{FONT}-BoldItalic"
    )
    other = Path(ziafont.__file__).parent / "fonts" / "DejaVuSans.ttf"
    pdfmetrics.registerFont(TTFont(OTHER, str(other)))
    pdfmetrics.registerFontFamily(OTHER, OTHER, OTHER, OTHER, OTHER)
    return frozenset(pdfmetrics.getFont(FONT).face.charToGlyph)


def _style(name: str, size: float, **values) -> ParagraphStyle:
    return ParagraphStyle(
        name,
        fontName=FONT,
        fontSize=size,
        leading=size * 1.35,
        autoLeading="max",  # lines with a high formula get more room
        spaceAfter=size * 0.6,
        **values,
    )


_LINE = colors.HexColor("#8a94a0")


# --- formulas ----------------------------------------------------------------------------


def _draw_formula(canvas: Canvas, formula: DrawnFormula, x: float, y: float) -> None:
    """``y`` is the line of text. The drawing is made of outlines, so it stays sharp."""
    box = re.search(r'viewBox="(\S+) (\S+) (\S+) (\S+)"', formula.svg)
    left = float(box[1])
    canvas.saveState()
    canvas.setFillColor(colors.black)
    for match in re.finditer(r'<path d="([^"]+)"|<rect ([^>]+)>', formula.svg):
        if match[2]:
            a = {k: float(v) for k, v in re.findall(r'(x|y|width|height)="([-\d.e]+)"', match[2])}
            canvas.rect(x + a["x"] - left, y - a["y"] - a["height"], a["width"], a["height"], 0, 1)
            continue
        path = canvas.beginPath()
        at = (0.0, 0.0)
        for command, values in re.findall(r"([MLQZ])([^MLQZ]*)", match[1]):
            v = [float(n) for n in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", values)]
            points = [(x + v[i] - left, y - v[i + 1]) for i in range(0, len(v) - 1, 2)]
            if command == "M":
                path.moveTo(*points[0])
            elif command == "L":
                for point in points:
                    path.lineTo(*point)
            elif command == "Q":
                for i in range(0, len(points) - 1, 2):
                    (cx, cy), (ex, ey) = points[i], points[i + 1]
                    path.curveTo(
                        at[0] + 2 / 3 * (cx - at[0]), at[1] + 2 / 3 * (cy - at[1]),
                        ex + 2 / 3 * (cx - ex), ey + 2 / 3 * (cy - ey), ex, ey,
                    )  # fmt: skip
                    at = (ex, ey)
            else:
                path.close()
            if points:
                at = points[-1]
        canvas.drawPath(path, stroke=0, fill=1)
    canvas.restoreState()


class _FormulaFlowable(Flowable):
    """A formula on its own line with its number."""

    def __init__(self, formula: DrawnFormula, number: str, size: float):
        super().__init__()
        self.formula, self.number, self.size = formula, number, size

    def wrap(self, width: float, _height: float) -> tuple[float, float]:
        self.width = width
        self.room = max(width - 18 * mm, 1)
        self.scale = min(1.0, self.room / self.formula.width)
        return width, self.formula.height * self.scale + self.size

    def draw(self) -> None:
        y = self.formula.descent * self.scale + self.size * 0.6
        canvas = self.canv
        canvas.saveState()
        canvas.translate((self.width - 18 * mm - self.formula.width * self.scale) / 2, y)
        canvas.scale(self.scale, self.scale)
        _draw_formula(canvas, self.formula, 0, 0)
        canvas.restoreState()
        canvas.setFont(FONT, self.size)
        canvas.drawRightString(self.width, y, self.number)


# --- the document ------------------------------------------------------------------------


class _Document(BaseDocTemplate):
    """Collects the headings for the table of contents and for the bookmarks."""

    def afterFlowable(self, flowable) -> None:
        level = getattr(flowable, "heading_level", None)
        if level is None:
            return
        key = flowable.heading_key
        self.canv.bookmarkPage(key)
        self.canv.addOutlineEntry(flowable.heading_plain, key, level, closed=level > 0)
        if level < 4:
            self.notify("TOCEntry", (level, flowable.heading_html, self.page, key))


class _PdfExport:
    def __init__(self, standard: Standard, options: ExportOptions, rasterize: Rasterizer | None):
        self.standard, self.options, self.rasterize = standard, options, rasterize
        self.known = _load_fonts()
        self.formulas: dict[str, DrawnFormula] = {}
        self.images: dict[str, bytes | None] = {}
        self.story: list = []
        self.count = 0
        self.outline_level = -1
        self.body = _style("body", 9.5, splitLongWords=1)
        self.item = _style("item", 9.5, leftIndent=8 * mm, bulletIndent=3 * mm)
        self.caption = _style("caption", 9, alignment=TA_CENTER, spaceBefore=4)
        self.caption.fontName = f"{FONT}-Bold"
        self.table_caption = self.caption.clone("table caption", keepWithNext=1)
        self.note = _style("note", 8, leftIndent=8 * mm)
        self.note_item = _style("note item", 8, leftIndent=16 * mm, bulletIndent=11 * mm)
        self.national = _style(
            "national", 9, leftIndent=8 * mm, backColor=colors.HexColor("#e7edf5"), borderPadding=3
        )

    # --- text ---

    def _escape(self, text: str) -> str:
        """Characters that the main font does not have are written with the other one."""
        result, missing = "", False
        for char in text:
            is_missing = ord(char) not in self.known and char not in "\n\t"
            if is_missing != missing:
                result += f'<font name="{OTHER}">' if is_missing else "</font>"
                missing = is_missing
            result += escape(char)
        return result + ("</font>" if missing else "")

    def _inline(self, text: str, size: float) -> str:
        parts, at = [], 0
        for match in INLINE.finditer(text):
            parts.append(self._escape(text[at : match.start()]))
            at = match.end()
            if match["bold"]:
                parts.append(f"<b>{self._escape(match['bold'])}</b>")
            elif match["picture"]:
                parts.append("[Picture]")  # only in titles, see _flowables
            else:
                parts.append(self._inline_formula(match["display"] or match["formula"], size))
        parts.append(self._escape(text[at:]))
        html = "".join(parts).replace("\n", "<br/>").replace("\t", "&nbsp;&nbsp; ")
        # The library drops the spaces beside a formula.
        return re.sub(r"(<onDraw [^>]*/>) ", r"\1&nbsp;", html.replace(" <img", "&nbsp;<img"))

    def _inline_formula(self, latex: str, size: float) -> str:
        simple = SIMPLE.fullmatch(re.sub(r"\\mathrm\{(\w+)\}", r"\1", latex.strip()))
        if simple:
            base = self._escape(simple[1])
            if re.fullmatch(r"[^\W\d_]{1,2}", simple[1]):
                base = f"<i>{base}</i>"
            small = f'size="{size * 0.7:.1f}"'
            tags = {"_": ("sub", size * 0.2), "^": ("super", size * 0.38)}
            return base + "".join(
                f'<{tags[kind][0]} rise="{tags[kind][1]:.1f}" {small}>{self._escape(index)}'
                f"</{tags[kind][0]}>"
                for kind, index in INDEX.findall(simple[2])
            )
        try:
            drawn = draw_formula(latex, size * 1.1, "black")
        except FormulaError:
            return f'<font color="#b3261e">{self._escape(latex)}</font>'
        key = str(len(self.formulas))
        self.formulas[key] = drawn
        # The picture keeps the place. The drawing comes after it, so that both stay on one line.
        return (
            f'<img src="{_EMPTY}" width="{drawn.width:.2f}" height="{drawn.height:.2f}" '
            f'valign="{-drawn.descent:.2f}"/><onDraw name="draw_formula" label="{key}"/>'
        )

    def _image(self, key: str) -> bytes | None:
        if key not in self.images:
            picture = self.standard.pictures.get(key)
            if picture is None:
                self.images[key] = None
            elif picture.media_type == "image/svg+xml":
                self.images[key] = self.rasterize(picture) if self.rasterize else None
            else:
                self.images[key] = picture_bytes(picture)
        return self.images[key]

    def _picture_size(self, key: str, widest: float) -> tuple[float, float]:
        image = Image(io.BytesIO(self._image(key)))
        width = min((self.standard.pictures[key].width or 400) * 0.75, widest)
        height = width * image.imageHeight / image.imageWidth
        if height > HEIGHT * 0.6:
            width, height = width * HEIGHT * 0.6 / height, HEIGHT * 0.6
        return width, height

    def _image_flowable(self, key: str, widest: float):
        data = self._image(key)
        if not data:
            return Paragraph("<i>[Picture not shown]</i>", self.note)
        width, height = self._picture_size(key, widest)
        return Image(io.BytesIO(data), width, height, hAlign="CENTER")

    def _flowables(
        self, text: str, style: ParagraphStyle, bullet: str = "", widest: float = WIDTH
    ) -> list:
        """A text as paragraphs, with its pictures between them."""
        result = []
        at = 0
        for match in [*LINK.finditer(text), None]:
            part = text[at : match.start() if match else len(text)]
            if part.strip() or (not match and not result):
                html = self._inline(part.strip("\n"), style.fontSize)
                result.append(Paragraph(html, style, bulletText=bullet or None))
                bullet = ""
            if match:
                at = match.end()
                result.append(self._image_flowable(match[2], widest - style.leftIndent))
        return result

    # --- blocks ---

    def blocks(
        self, text: str, style: ParagraphStyle, item: ParagraphStyle, first: str = ""
    ) -> None:
        found = blocks(text)
        if first and (not found or found[0].kind != "paragraph"):
            found.insert(0, Block("paragraph"))
        for i, block in enumerate(found):
            if block.kind == "table":
                self.story += [self._table(block), Spacer(1, 6)]
            elif block.kind == "formula":
                self.story.append(self._display(block, style.fontSize))
            elif block.kind == "item":
                self.story += self._flowables(block.text, item, "•")
            elif is_caption(block.text):
                above = block.text.startswith("Table")
                self.story += self._flowables(
                    block.text, self.table_caption if above else self.caption
                )
            else:
                self.story += self._flowables((first if not i else "") + block.text, style)

    def _display(self, block: Block, size: float):
        try:
            return _FormulaFlowable(
                draw_formula(block.text, size * 1.2, "black", True), block.number, size
            )
        except FormulaError:
            return Paragraph(self._escape(f"{block.text} {block.number}"), self.body)

    def _column_widths(self, block: Block, size: float) -> list[float]:
        """Every column gets room for its longest word, the rest goes to the longer texts."""
        columns = len(block.rows[0])
        least, wanted = [size * 1.2] * columns, [size * 1.2] * columns
        cells = [(j, cell) for row in block.rows for j, cell in enumerate(row) if cell]
        # Cells over several columns come last, and ask only for what is still missing.
        for j, cell in sorted(cells, key=lambda item: item[1].across):
            low, high = self._cell_widths(cell.text, size)
            own = slice(j, j + cell.across)
            for widths, need in ((least, low), (wanted, high)):
                missing = need - sum(widths[own])
                if missing > 0:
                    widths[own] = [width + missing / cell.across for width in widths[own]]
        wanted = [max(pair) for pair in zip(least, wanted, strict=True)]
        if sum(least) >= WIDTH:
            return [width * WIDTH / sum(least) for width in least]
        if sum(wanted) <= WIDTH:
            return wanted
        spare = (WIDTH - sum(least)) / max(sum(wanted) - sum(least), 1)
        return [a + (b - a) * spare for a, b in zip(least, wanted, strict=True)]

    def _cell_widths(self, text: str, size: float) -> tuple[float, float]:
        """The least width and the wanted one."""
        low = high = size * 1.2
        for match in LINK.finditer(text):
            if self._image(match[2]):
                width = min(self._picture_size(match[2], WIDTH)[0], WIDTH * 0.5) + 6
                low, high = max(low, width * 0.6), max(high, width)
        plain = plain_text(LINK.sub("", text))
        longest_word = max(map(len, plain.split()), default=0)
        longest_line = max(map(len, plain.split("\n")))
        low = max(low, longest_word * size * 0.58 + 5)
        return low, max(high, min(longest_line * size * 0.52 + 6, WIDTH * 0.45))

    def _table(self, block: Block) -> Table:
        columns = len(block.rows[0])
        size = 8 if columns <= 8 else 6 if columns <= 16 else 4.2
        style = ParagraphStyle(
            "cell",
            fontName=FONT,
            fontSize=size,
            leading=size * 1.3,
            autoLeading="max",
            splitLongWords=1,
        )
        widths = self._column_widths(block, size)

        def build(with_rows_merged: bool) -> tuple[Table, list]:
            spans, data = [], []
            for i, row in enumerate(block.rows):
                line = []
                for j, cell in enumerate(row):
                    if cell is None:
                        line.append("")
                        continue
                    down = cell.down if with_rows_merged else 1
                    if cell.across > 1 or down > 1:
                        spans.append(("SPAN", (j, i), (j + cell.across - 1, i + down - 1)))
                    room = sum(widths[j : j + cell.across]) - 5
                    content = self._flowables(cell.text, style, widest=room) if cell.text else ""
                    if r"\frac" in cell.text:
                        content = [Spacer(1, size * 0.5), *content]  # it is higher than a line
                    line.append(content)
                data.append(line)
            table = Table(data, colWidths=widths, hAlign="CENTER")
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, _LINE),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 2 if columns <= 16 else 1),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 2 if columns <= 16 else 1),
                        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                        *spans,
                    ]
                )
            )
            return table, spans

        table, spans = build(True)
        # A cell over many rows cannot be cut at the end of a page. If it is too high, the rows
        # are not merged, which keeps the whole text.
        table.wrap(WIDTH, HEIGHT)
        heights = table._rowHeights
        for _, (_, top), (_, bottom) in spans:
            if sum(heights[top : bottom + 1]) > HEIGHT * 0.95:
                return build(False)[0]
        return table

    # --- structure ---

    def section(self, section: Section, level: int) -> None:
        size = max(14 - 1.5 * level, 9.5)
        style = _style(f"heading {level}", size, spaceBefore=size * 0.8, keepWithNext=1)
        html = f"<b>{self._inline(heading_text(section), size)}</b>"
        heading = Paragraph(html, style)
        # Bookmarks may only go one level deeper at a time.
        self.outline_level = min(level, self.outline_level + 1)
        heading.heading_level = self.outline_level
        heading.heading_key = str(section.id)
        heading.heading_plain = plain_text(heading_text(section, "  "))
        heading.heading_html = self._escape(heading.heading_plain)
        self.story.append(heading)
        self._national(section)
        for article in section.articles:
            self.article(article)
        for part in section.sections:
            self.section(part, level + 1)
            self.outline_level = min(self.outline_level, level + 1)

    def article(self, article: Article) -> None:
        self.count += 1
        first = f"({article.number})\t" if article.number else ""
        if article.title:
            first += f"**{article.title}** "
        self.blocks(article.body, self.body, self.item, first)
        self.blocks(article.notes, self.note, self.note_item)
        self._national(article)
        if self.options.rationale and article.rationale:
            self.blocks(article.rationale, self.note, self.note_item, "**Rationale:** ")

    def _national(self, node: Section | Article) -> None:
        found = national_text(node, self.options)
        if found:
            self.blocks(found[1], self.national, self.note_item, f"**{found[0]}**  ")

    def write(self, path: Path) -> None:
        lines = cover(self.standard, self.options)
        title = _style("title", 18, spaceBefore=60 * mm)
        self.story += self._flowables(lines[0] if lines else "Standard", title)
        for line in lines[1:]:
            self.story += self._flowables(line, _style("subtitle", 12))
        self.story.append(PageBreak())
        contents = TableOfContents(dotsMinLevel=0)
        contents.levelStyles = [
            _style(f"contents {i}", 9, leftIndent=i * 6 * mm, rightIndent=8 * mm, firstLineIndent=0)
            for i in range(4)
        ]
        self.story += [
            Paragraph("<b>Contents</b>", _style("contents", 12)),
            contents,
            PageBreak(),
        ]
        for section in self.standard.sections:
            self.outline_level = -1
            self.section(section, 0)

        formulas = self.formulas
        footer = f"{self.standard.code}   {self.standard.version}".strip()
        known_footer = plain_text(footer)

        class PdfCanvas(Canvas):
            """Draws the formulas at the places kept free for them in the lines."""

            def getNamedCB(self, name):
                if name != "draw_formula":
                    return super().getNamedCB(name)
                return lambda canvas, _kind, label: _draw_formula(
                    canvas,
                    formulas[label],
                    canvas._curr_tx_info["cur_x"] - formulas[label].width,
                    canvas._curr_tx_info["cur_y"],
                )

        def page(canvas: Canvas, document) -> None:
            canvas.setFont(FONT, 8)
            canvas.drawString(MARGIN, 12 * mm, known_footer)
            canvas.drawRightString(A4[0] - MARGIN, 12 * mm, str(document.page))

        document = _Document(
            str(path),
            pagesize=A4,
            title=" ".join(lines[:2]),
            author="",
            creator="normia",
            leftMargin=MARGIN,
            rightMargin=MARGIN,
        )
        frame = Frame(MARGIN, MARGIN + 4 * mm, WIDTH, HEIGHT, 0, 0, 0, 0)
        document.addPageTemplates(PageTemplate("page", [frame], onPage=page))
        document.multiBuild(self.story, canvasmaker=PdfCanvas)


def write_pdf(
    standard: Standard, path: Path, options: ExportOptions, rasterize: Rasterizer | None = None
) -> int:
    """Returns the number of articles."""
    export = _PdfExport(standard, options, rasterize)
    export.write(path)
    return export.count
