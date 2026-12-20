"""Read the tables of a PDF file. The cells are found from the lines drawn around them."""

from __future__ import annotations

import ctypes
import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from normia.core.importing.word import ImportFailed

THIN = 2.0  # points: a drawn shape that is not thicker than this is a line
NEAR = 1.5  # lines closer than this are the same one
_BULLETS = "•●○▪–·"


@dataclass
class PdfTables:
    rows: list[list[str]] = field(default_factory=list)  # all with the wanted number of cells
    beside: str = ""  # the text outside the tables of the first page that has one
    saved: str = ""


@dataclass
class _Line:
    """One printed line inside a cell."""

    text: str
    left: float
    right: float
    top: float
    bottom: float


@dataclass
class _Row:
    cells: list[list[_Line]]
    borders: list[float]


def read_tables(path: Path, columns: int) -> PdfTables:
    """All the rows with this number of columns, in reading order.

    A row cut by the end of a page becomes one row again.
    """
    try:
        document = pdfium.PdfDocument(path.read_bytes())
    except pdfium.PdfiumError as error:
        raise ImportFailed("This PDF file cannot be read. It may be damaged or locked.") from error
    try:
        result = PdfTables(saved=_date(document))
        has_text = False
        heading: list[str] | None = None
        for page in document:
            text = page.get_textpage()
            has_text = has_text or text.count_chars() > 0
            rows, beside = _page_rows(page, text, columns)
            if rows and not result.rows:
                result.beside = beside
            for position, row in enumerate(rows):
                cells = [_join(lines, row.borders, i) for i, lines in enumerate(row.cells)]
                if not any(cells):
                    continue
                if heading is None:
                    heading = cells
                elif cells == heading:
                    continue  # repeated on every page
                elif _continues(cells, rows[:position], heading):
                    _append(result.rows[-1], cells)
                    continue
                result.rows.append(cells)
        if not has_text:
            raise ImportFailed(
                "This PDF file contains only pictures of pages, without text. normia cannot "
                "read scanned pages."
            )
        return result
    finally:
        document.close()


def _date(document: pdfium.PdfDocument) -> str:
    """ "D:20230623101500+02'00'" becomes "2023-06-23 10:15"."""
    for key in ("ModDate", "CreationDate"):
        written = document.get_metadata_value(key)
        if found := re.match(r"(?:D:)?(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)", written):
            year, month, day, hour, minute = found.groups()
            return f"{year}-{month}-{day} {hour}:{minute}"
    return ""


# --- the grid ----------------------------------------------------------------------------


def _page_rows(page, text, columns: int) -> tuple[list[_Row], str]:
    upright, level = _lines(page)
    bands = []  # (top, bottom, positions of the upright lines)
    # Some programs draw no line where the page cuts a row: there the upright lines just end.
    ends = [y for _, low, high in upright for y in (low, high)]
    heights = _same([*(y for y, _, _ in level), *ends])
    for bottom, top in zip(heights, heights[1:], strict=False):
        middle = (bottom + top) / 2
        borders = _same(x for x, low, high in upright if low <= middle <= high)
        if len(borders) != columns + 1:
            continue
        bands.append((top, bottom, borders))
    bands.reverse()  # from the top of the page
    bands = _merge(bands, level)
    rows = [_Row([[] for _ in range(columns)], borders) for _, _, borders in bands]
    beside = _fill(text, bands, rows)
    return rows, beside


def _lines(page) -> tuple[list, list]:
    """The upright lines as (x, low, high) and the level ones as (y, left, right)."""
    upright, level = [], []
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=5):
        left, bottom, right, top = item.get_bounds()
        sides = [(left, bottom, right, top)]
        if right - left > THIN and top - bottom > THIN:
            if not _is_drawn_frame(item):
                continue
            sides = [
                (left, bottom, left, top),
                (right, bottom, right, top),
                (left, bottom, right, bottom),
                (left, top, right, top),
            ]
        for x0, y0, x1, y1 in sides:
            if x1 - x0 <= THIN:
                upright.append(((x0 + x1) / 2, y0, y1))
            if y1 - y0 <= THIN:
                level.append(((y0 + y1) / 2, x0, x1))
    return upright, level


def _is_drawn_frame(item) -> bool:
    """A rectangle with an outline, not a coloured background."""
    fill, stroke = ctypes.c_int(), ctypes.c_int()
    if not raw.FPDFPath_GetDrawMode(item, fill, stroke):
        return False
    return bool(stroke.value) and raw.FPDFPath_CountSegments(item) in (4, 5)


def _same(values) -> list[float]:
    """Sorted, with neighbours closer than NEAR taken as one."""
    result: list[float] = []
    for value in sorted(values):
        if not result or value - result[-1] > NEAR:
            result.append(value)
    return result


def _merge(bands: list, level: list) -> list:
    """Two bands are one row, unless a line goes all the way across between them."""
    result: list = []
    for top, bottom, borders in bands:
        if result and abs(result[-1][1] - top) <= NEAR:
            parts = sorted((x0, x1) for y, x0, x1 in level if abs(y - top) <= NEAR)
            reached = borders[0] + NEAR
            for x0, x1 in parts:
                if x0 <= reached + NEAR:
                    reached = max(reached, x1)
            if reached < borders[-1] - 2 * NEAR:
                result[-1] = (result[-1][0], bottom, result[-1][2])
                continue
        result.append((top, bottom, borders))
    return result


# --- the text ----------------------------------------------------------------------------


def _fill(text, bands: list, rows: list[_Row]) -> str:
    """Put every character into its cell. Returns the text that is in none."""
    beside: list[str] = []
    box = [ctypes.c_double() for _ in range(4)]
    cell: list[_Line] | None = None
    gap = False
    before = None
    for index in range(text.count_chars()):
        character = _character(text, index)
        if raw.FPDFText_IsGenerated(text, index) == 1 or character.isspace():
            gap = True
            beside.append("\n" if character in "\r\n" else " ")
            continue
        raw.FPDFText_GetCharBox(text, index, *box)
        left, right, bottom, top = (value.value for value in box)
        if not character or (character, left, bottom) == before:
            continue  # Word prints the letters of its formulas twice, at the same place
        before = (character, left, bottom)
        x, y = (left + right) / 2, (bottom + top) / 2
        place = None
        for number, (high, low, borders) in enumerate(bands):
            if low <= y <= high and borders[0] <= x <= borders[-1]:
                place = rows[number].cells[bisect_right(borders, x) - 1]
                break
        if place is None:
            beside.append(character)
            cell, gap = None, False
            continue
        line = place[-1] if place else None
        if line is None or place is not cell or left < line.right - (right - left) - 2:
            if line is None or left < line.right - 2 or y < line.bottom:
                if "\ue000" <= character <= "\uf8ff":
                    character = "• "  # a sign of a special font at the start of a line
                place.append(_Line(character, left, right, top, bottom))
                cell, gap = place, False
                continue
        line.text += f" {character}" if gap else character
        line.right = max(line.right, right)
        line.top, line.bottom = max(line.top, top), min(line.bottom, bottom)
        cell, gap = place, False
    return "".join(beside)


def _character(text, index: int) -> str:
    """One character. Empty for the second half of a pair."""
    code = raw.FPDFText_GetUnicode(text, index)
    if code in (0x02, 0xFFFE):
        return "-"  # at the end of a line
    if code == 0xF0E0:
        return "→"  # of the font Wingdings, Word makes it from "-->"
    if 0xD800 <= code < 0xDC00:
        second = raw.FPDFText_GetUnicode(text, index + 1)
        if not 0xDC00 <= second < 0xE000:
            return "\ufffd"
        code = 0x10000 + ((code - 0xD800) << 10) + (second - 0xDC00)
    elif 0xDC00 <= code < 0xE000 or code == 0:
        return ""
    if 0x1D400 <= code < 0x1D800:  # the slanted letters of formulas
        return unicodedata.normalize("NFKC", chr(code))
    return chr(code)


def _join(lines: list[_Line], borders: list[float], column: int) -> str:
    """Undo the line breaks made by the width of the cell, keep those of the author."""
    if not lines:
        return ""
    space = borders[column + 1] - borders[column]
    edge = borders[column + 1] - min(line.left - borders[column] for line in lines)
    result = lines[0].text
    for before, line in zip(lines, lines[1:], strict=False):
        first = line.text.split(" ")[0]
        width = (line.right - line.left) * (len(first) + 1) / max(len(line.text), 1)
        if line.text[0] in _BULLETS or (before.right + width < edge - 0.04 * space):
            result += "\n" + line.text
        elif re.search(r"\w[-/]$", before.text):
            result += line.text
        else:
            result += " " + line.text
    return result


# --- rows cut by the end of a page -------------------------------------------------------


def _continues(cells: list[str], above: list[_Row], heading: list[str]) -> bool:
    """The first row of a page without a label and a type goes on from the page before."""
    for row in above:
        written = [_join(lines, row.borders, i) for i, lines in enumerate(row.cells)]
        if any(written) and written != heading:
            return False
    return not cells[0] and not cells[4]


def _append(row: list[str], cells: list[str]) -> None:
    for column, text in enumerate(cells):
        if text and row[column]:
            ends = row[column][-1] in ".:;!?" or text[0] in _BULLETS
            row[column] += ("\n" if ends else " ") + text
        elif text:
            row[column] = text
