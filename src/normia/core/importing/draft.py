"""Turn the blocks of a Word draft into a Standard.

Nothing is dropped silently: what cannot be placed properly stays in the text of the nearest
article, which gets the CHECK_TAG tag and an entry in the report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from normia.core.annexes import find_open_points
from normia.core.importing.source import describe
from normia.core.importing.word import Changes, Paragraph, Table, read_word
from normia.core.models import Article, Section, Standard
from normia.core.outline import reference, walk
from normia.core.pictures import without_pictures

CHECK_TAG = "import-check"

_ARTICLE = re.compile(r"\s*\((\d+[a-z]?|x)\)\s*")
_NOTE = re.compile(r"NOTES?\b|Note \d* ?to entry", re.UNICODE)
_NUMBER = re.compile(r"((?:[A-Z]|\d+)(?:\.(?:\d+|x))+)\s+|((?:[A-Z]|\d+))\t\s*")
_ANNEX = re.compile(r"(?:Annex|Annexe|Anhang)\s+([A-Z])\s*", re.IGNORECASE)
_FORMULA_NUMBER = re.compile(r"\(([A-Z]?\.?\d+(?:[.-]\d+)*[a-z]?)\)")
_LATEX = re.compile(r"\$[^$]*\$")
_CODE = re.compile(r"\b(?:pr|Fpr)?EN\s\d+(?:-\d+)*")


@dataclass(frozen=True)
class Remark:
    """Something the user should look at after the import."""

    node_id: UUID | None
    message: str


@dataclass
class ImportedDraft:
    standard: Standard
    remarks: list[Remark] = field(default_factory=list)
    tracked_changes: int = 0
    saved: str = ""  # when the file was last saved


def import_draft(path: Path, changes: Changes = Changes.ACCEPTED) -> ImportedDraft:
    word = read_word(path, changes)
    builder = _Builder()
    for block in word.blocks:
        if isinstance(block, Paragraph):
            builder.paragraph(block)
        else:
            builder.table(block)
    result = builder.finish()
    result.tracked_changes = word.tracked_changes
    result.saved = word.saved
    result.standard.pictures = word.pictures
    builder.report_pictures(word.picture_problems)
    find_open_points(result.standard)
    if not result.standard.title:
        result.standard.title = path.stem
    if word.footnotes:
        result.remarks.append(Remark(None, f"{word.footnotes} footnotes were not imported"))
    if word.unknown_symbols:
        codes = ", ".join(sorted(word.unknown_symbols))
        result.remarks.append(Remark(None, f"Unknown symbols were replaced by �: {codes}"))
    options = ""
    if word.tracked_changes:
        side = "before" if changes is Changes.ORIGINAL else "with"
        options = f"Text {side} its {word.tracked_changes} tracked changes"
    result.standard.source = describe(path, "Word draft", word.saved, options)
    result.standard.source.remarks = [remark.message for remark in result.remarks]
    return result


class _Builder:
    def __init__(self):
        self.standard = Standard()
        self.remarks: list[Remark] = []
        self.path: list[tuple[int, Section]] = []  # open sections with their depth
        self.article: Article | None = None
        self.cover: list[str] = []
        self.contents = 0
        self.in_notes = False
        self.last_was_item = False

    @property
    def section(self) -> Section | None:
        return self.path[-1][1] if self.path else None

    # --- paragraphs ----------------------------------------------------------------------

    def paragraph(self, block: Paragraph) -> None:
        style = block.style.casefold()
        if style.startswith("toc") or style == "zzcontents":
            self.contents += bool(block.text)
            return
        if block.heading is not None and self._is_title(block):
            self._heading(block)
            return
        if self.section is None:
            if block.text:
                self.cover.append(block.text)
            return
        if block.text:
            self._text(block)
        self._drawings(block)

    def _is_title(self, block: Paragraph) -> bool:
        """Some formulas have a heading style by mistake: "[N/mm²] (A.1)"."""
        has_number = bool(block.number or _NUMBER.match(block.text))
        text = without_pictures(block.text)
        return has_number or not block.text or bool(re.search(r"[^\W\d_]{3}", text))

    def _heading(self, block: Paragraph) -> None:
        number, title = block.number.rstrip("."), block.text
        annex = _ANNEX.match(title)
        literal = _NUMBER.match(title)
        if annex:
            number = annex[1].upper()
        elif literal:
            number = literal[1] or literal[2]
            title = title[literal.end() :]
        title = " ".join(title.split())
        if not title and not number:
            return
        depth = number.count(".") + 1 if number else block.heading
        while self.path and self.path[-1][0] >= depth:
            self.path.pop()
        section = Section(number=number, title=title)
        (self.section or self.standard).sections.append(section)
        self.path.append((depth, section))
        self.article = None
        self.in_notes = False
        if "x" in number:
            self._remark(section.id, f"{number} {title}: the number is not final")
        self._drawings(block)

    def _text(self, block: Paragraph) -> None:
        section, text = self.section, block.text
        if not section.title and not section.articles and not section.sections:
            section.title = " ".join(text.split())  # a term on its own line below its number
            return
        generated = _ARTICLE.fullmatch(block.number)
        literal = _ARTICLE.match(text)
        if literal or generated:
            number = literal[1] if literal else generated[1]
            self.article = Article(number=number, body=text[literal.end() :] if literal else text)
            section.articles.append(self.article)
            self.in_notes = False
            self.last_was_item = False
            if number == "x":
                self._remark(self.article.id, f"{section.number}(x): the number is not final")
            return
        is_item = bool(block.number)
        if is_item:
            text = f"- {text}" if block.number == "-" else f"{block.number} {text}"
        if _NOTE.match(text):
            self.in_notes = True
        elif self.in_notes:
            # Text after a note belongs to it only if it is styled as a note.
            self.in_notes = "note" in block.style.casefold()
        self._append(text, is_item, notes=self.in_notes)

    def _append(self, text: str, is_item: bool = False, notes: bool = False) -> None:
        if self.article is None:
            self.article = Article()
            self.section.articles.append(self.article)
        name = "notes" if notes else "body"
        before = getattr(self.article, name)
        gap = "" if not before else "\n" if is_item and self.last_was_item else "\n\n"
        setattr(self.article, name, before + gap + text)
        self.last_was_item = is_item

    def _drawings(self, block: Paragraph) -> None:
        """Word can draw shapes and labels itself, often on top of a picture."""
        if block.labels:
            self._append(f"[Labels on the drawing: {' | '.join(block.labels.split(chr(10)))}]")
            self._check("the labels of a drawing were imported as a list")
        elif block.drawings and not block.text:
            self._append("[Drawing made in Word, not imported]")
        if block.drawings:
            self._check("shapes drawn in Word were not imported")

    # --- tables --------------------------------------------------------------------------

    def table(self, block: Table) -> None:
        cells = [cell for row in block.rows for cell in row]
        if not any(cells) and not block.drawings:
            return
        if self.section is None:
            self.cover += [cell for cell in cells if cell]
            return
        numbers = [m for c in cells if (m := _FORMULA_NUMBER.fullmatch(c.strip()))]
        if len(block.rows) == 1 and len(numbers) == 1:
            lines = [
                line
                for cell in cells
                if cell.strip() != numbers[0][0]
                for line in cell.split("\n")
                if line.strip()
            ]
            words = [
                line
                for line in lines
                if "](picture:" in line or re.search(r"[a-z]{4}", _LATEX.sub("", line))
            ]
            formula = " ".join(line for line in lines if line not in words)
            if formula:
                text = " ".join(formula.replace("$", "").split())
                self._append(f"$${text}$$ {numbers[0][0]}")
                for line in words:
                    self._append(line)
                self._check(f"formula {numbers[0][0]} should be compared with the source")
            else:
                # A formula mixed with words, or stored as a picture, stays as it is.
                words = words or ["[Formula not imported]"]
                self._append(f"{words[0]} {numbers[0][0]}")
                for line in words[1:]:
                    self._append(line)
                self._check(f"formula {numbers[0][0]} should be compared with the source")
            return
        self._append(_markdown(block))
        if block.drawings:
            self._check("shapes drawn in Word were not imported")

    # --- result --------------------------------------------------------------------------

    def _check(self, message: str) -> None:
        article, section = self.article, self.section
        where = section.number or section.title
        number = f"({article.number})" if article.number else ""
        if CHECK_TAG not in article.tags:
            article.tags = [*article.tags, CHECK_TAG]
        self._remark(article.id, f"{where}{number}: {message}")

    def _remark(self, node_id: UUID | None, message: str) -> None:
        remark = Remark(node_id, message)
        if remark not in self.remarks:
            self.remarks.append(remark)

    def report_pictures(self, problems: dict[str, str]) -> None:
        for entry in walk(self.standard):
            node = entry.node
            if not isinstance(node, Article):
                continue
            text = f"{node.body}\n{node.notes}"
            messages = [m for key, m in problems.items() if key in text]
            if "[Picture not imported" in text or "[Picture missing" in text:
                messages.append("a picture was not imported")
            for message in messages:
                if CHECK_TAG not in node.tags:
                    node.tags = [*node.tags, CHECK_TAG]
                self._remark(node.id, f"{reference(entry)}: {message}")

    def finish(self) -> ImportedDraft:
        cover = "\n".join(self.cover)
        code = _CODE.search(cover)
        if code:
            self.standard.code = " ".join(code[0].split())
            titles = self.cover[next(i for i, t in enumerate(self.cover) if code[0] in t) + 1 :]
            if titles:
                self.standard.title = " ".join(titles[0].split())
        if self.contents:
            self._remark(None, f"The table of contents was left out ({self.contents} lines)")
        if self.cover:
            self._remark(
                None, "Text before the first heading was left out: " + " | ".join(self.cover)
            )
        if not self.standard.sections:
            self._remark(None, "No headings were found, so nothing could be imported")
        return ImportedDraft(self.standard, self.remarks)


def _markdown(table: Table) -> str:
    """Merged cells are written as in MultiMarkdown: "||" to the left and "^^" upwards."""
    width = max(len(row) for row in table.rows)
    lines = []
    for i, row in enumerate(table.rows):
        line = "|"
        for j in range(width):
            text = row[j].replace("|", r"\|").replace("\n", "<br>") if j < len(row) else ""
            merged = table.merged.get((i, j))
            if merged == "left" and not text:
                line += "|"
            elif merged == "above" and not text:
                line += " ^^ |"
            else:
                line += f" {text} |"
        lines.append(line)
    lines.insert(1, "|" + " --- |" * width)
    return "\n".join(lines)
