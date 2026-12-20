"""Turn the Markdown of the texts into HTML for reading.

Supports what the texts use: paragraphs, lists, tables, **bold**, pictures, and formulas
between dollar signs. Simple formulas such as $T_{Ed}$ become normal text with indices; the
others become images with the address ``formula:...``, which the window draws.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape
from urllib.parse import quote, unquote

from normia.core.models import Article, Picture, Section, Standard
from normia.core.pictures import LINK

FORMULA = "formula:"
DISPLAY = "display-formula:"

INLINE = re.compile(
    r"(?P<picture>!\[[^\]]*\]\(picture:[0-9a-f]+\))"
    r"|\$\$(?P<display>[^$\n]+)\$\$"
    r"|\$(?P<formula>[^$\n]+)\$"
    r"|\*\*(?P<bold>[^*\n]+)\*\*"
)
SIMPLE = re.compile(r"([^\\_^{}$]*)((?:[_^]\{[^{}\\]*\})*)")
INDEX = re.compile(r"([_^])\{([^{}]*)\}")
_DISPLAY_LINE = re.compile(r"\$\$([^$\n]+)\$\$\s*(\([^()]+\))?")


def formula_of(address: str) -> tuple[str, bool, str]:
    """The LaTeX text of an image address, whether it has its own line, and its colour."""
    address, _, colour = address.partition("#")
    display = address.startswith(DISPLAY)
    latex = unquote(address.removeprefix(DISPLAY).removeprefix(FORMULA))
    return latex, display, f"#{colour}" if colour else ""


def _formula(latex: str, display: bool = False, colour: str = "") -> str:
    latex = latex.strip()
    simple = SIMPLE.fullmatch(re.sub(r"\\mathrm\{(\w+)\}", r"\1", latex))
    if simple and not display:
        base = escape(simple[1])
        if re.fullmatch(r"[^\W\d_]{1,2}", simple[1]):
            base = f"<i>{base}</i>"
        tags = {"_": "sub", "^": "sup"}
        indices = (f"<{tags[k]}>{escape(v)}</{tags[k]}>" for k, v in INDEX.findall(simple[2]))
        return base + "".join(indices)
    return f'<img src="{DISPLAY if display else FORMULA}{quote(latex, safe="")}{colour}">'


def inline_html(
    text: str, pictures: dict[str, Picture] | None = None, widest: int = 0, colour: str = ""
) -> str:
    """One piece of text without lists and tables."""
    result, at = [], 0
    for match in INLINE.finditer(text):
        result.append(escape(text[at : match.start()]))
        at = match.end()
        if match["picture"]:
            result.append(_picture(match["picture"], pictures or {}, widest))
        elif match["bold"]:
            result.append(f"<b>{escape(match['bold'])}</b>")
        else:
            result.append(
                _formula(match["display"] or match["formula"], bool(match["display"]), colour)
            )
    result.append(escape(text[at:]))
    return "".join(result).replace("\n", "<br>").replace("\t", "&nbsp;&nbsp; ")


def _picture(link: str, pictures: dict[str, Picture], widest: int) -> str:
    key = LINK.fullmatch(link)[2]
    picture = pictures.get(key)
    if picture is None:
        return "<i>[Picture missing]</i>"
    width = min(picture.width or 400, widest or 10_000)
    return f'<img src="picture:{key}" width="{width}">'


@dataclass
class Block:
    """A part of a text: "paragraph", "item", "formula" or "table"."""

    kind: str
    text: str = ""
    number: str = ""  # of a formula, with brackets
    rows: list[list[TableCell | None]] = field(default_factory=list)  # None: part of another cell


@dataclass
class TableCell:
    text: str
    across: int = 1
    down: int = 1


def blocks(text: str) -> list[Block]:
    """Cut a text into paragraphs, list items, formulas on their own line, and tables."""
    result: list[Block] = []
    paragraph: list[str] = []
    table: list[str] = []

    def close() -> None:
        if paragraph:
            result.append(Block("paragraph", "\n".join(paragraph)))
            paragraph.clear()
        if table:
            result.append(Block("table", rows=_grid(table)))
            table.clear()

    for line in text.split("\n"):
        if line.startswith("|"):
            if paragraph:
                close()
            table.append(line)
            continue
        if table:
            close()
        display = _DISPLAY_LINE.fullmatch(line.strip())
        if display:
            close()
            result.append(Block("formula", display[1], display[2] or ""))
        elif line.startswith("- "):
            close()
            result.append(Block("item", line[2:]))
        elif line.strip():
            paragraph.append(line)
        else:
            close()
    close()
    return result


def _cells(line: str) -> list[str | None]:
    """The texts of a row. None is a cell merged with the one on its left."""
    line = line.strip().removeprefix("|")
    line = line[:-1] if line.endswith("|") and not line.endswith(r"\|") else line
    cells = re.split(r"(?<!\\)\|", line)
    return [
        c.strip().replace(r"\|", "|").replace("<br>", "\n") if c or not i else None
        for i, c in enumerate(cells)
    ]


def _grid(lines: list[str]) -> list[list[TableCell | None]]:
    rows = [
        _cells(line)
        for position, line in enumerate(lines)
        if position != 1 or not re.fullmatch(r"[|\s:-]+", line)
    ]
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    result: list[list[TableCell | None]] = []
    for i, row in enumerate(rows):
        cells: list[TableCell | None] = []
        for j, text in enumerate(row):
            if text is None or (text == "^^" and i):
                cells.append(None)
                continue
            across = next((k for k in range(j + 1, width) if row[k] is not None), width) - j
            down = 1
            while i + down < len(rows) and rows[i + down][j] == "^^":
                down += 1
            cells.append(TableCell(text, across, down))
        result.append(cells)
    return result


def to_html(text: str, pictures: dict[str, Picture] | None = None, widest: int = 0) -> str:
    """A complete text with paragraphs, lists and tables."""
    pictures = pictures or {}
    result: list[str] = []
    in_list = False
    for block in blocks(text):
        if in_list != (block.kind == "item"):
            in_list = not in_list
            result.append("<ul>" if in_list else "</ul>")
        if block.kind == "item":
            result.append(f"<li>{inline_html(block.text, pictures, widest)}</li>")
        elif block.kind == "paragraph":
            result.append(f"<p>{inline_html(block.text, pictures, widest)}</p>")
        elif block.kind == "formula":
            result.append(
                f'<table width="100%"><tr><td align="center">{_formula(block.text, True)}</td>'
                f'<td align="right" width="60" valign="middle">{escape(block.number)}</td>'
                "</tr></table>"
            )
        else:
            result.append(_table_html(block, pictures, widest))
    return "".join(result) + ("</ul>" if in_list else "")


def _table_html(block: Block, pictures: dict[str, Picture], widest: int) -> str:
    largest = widest // 2 if len(block.rows[0]) > 1 else widest
    html = ['<table border="1" cellspacing="0" cellpadding="3" style="border-collapse:collapse">']
    for row in block.rows:
        html.append("<tr>")
        for cell in row:
            if cell is None:
                continue
            spans = (f' colspan="{cell.across}"' if cell.across > 1 else "") + (
                f' rowspan="{cell.down}"' if cell.down > 1 else ""
            )
            html.append(f"<td{spans}>{inline_html(cell.text, pictures, largest)}</td>")
        html.append("</tr>")
    return "".join(html) + "</table>"


def node_html(
    node: Standard | Section | Article, pictures: dict[str, Picture], widest: int = 0
) -> str:
    """A paragraph, or a whole clause as it reads in print."""
    if isinstance(node, Article):
        number = f"({node.number}) " if node.number else ""
        title = f"**{node.title}** " if node.title else ""
        body = to_html(f"{number}{title}{node.body}", pictures, widest)
        notes = to_html(node.notes, pictures, widest) if node.notes else ""
        return body + (
            f'<div style="margin-left:24px"><small>{notes}</small></div>' if notes else ""
        )
    parts = []
    if isinstance(node, Section):
        level = min(node.number.count(".") + 2, 5)
        title = inline_html(f"{node.number}  {node.title}".strip())
        parts.append(f"<h{level}>{title}</h{level}>")
        parts += [node_html(article, pictures, widest) for article in node.articles]
    else:
        title = " – ".join(part for part in (node.code, node.title) if part)
        parts.append(f"<h1>{inline_html(title)}</h1>")
    parts += [node_html(section, pictures, widest) for section in node.sections]
    return "".join(parts)


def plain_text(text: str) -> str:
    """For lists and for searching: "$T_{Ed}$" becomes "TEd"."""
    text = LINK.sub("[picture]", text)
    text = re.sub(r"\\(?:dot|ddot|hat|bar|vec|tilde|mathrm|overline|frac|sqrt)\b", "", text)
    return re.sub(r"\$([^$\n]+)\$", lambda m: re.sub(r"[_^{}]", "", m[1]), text)
