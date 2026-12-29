"""Read a committee comment table and attach each comment to the paragraph it is about."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from normia.core.importing.pdf_table import PdfTables, read_tables
from normia.core.importing.source import describe
from normia.core.importing.word import Changes, ImportFailed, Table, open_word, read_word
from normia.core.models import Article, Comment, CommentRound, Decision, Section, Standard
from normia.core.outline import walk

COLUMNS = 8

# The codes used by CEN/TC 250/SC 3. See SPEC.md, section 5.1.
CODES = {
    "1": Decision.ACCEPTED,
    "2": Decision.PARTLY_ACCEPTED,
    "3": Decision.REFUSED,
    "4": Decision.OPEN,
    "5": Decision.ACCEPTED,
    "6": Decision.OPEN,
}

_CODE = re.compile(r"(?<![\w.)])\(([1-6])\)")
_WORDS = (
    (re.compile(r"(partly|partially)\s+acc\w*ed|accepted with", re.IGNORECASE), "2"),
    (re.compile(r"not\s+acc\w*ed|reject\w*|refused", re.IGNORECASE), "3"),
    (re.compile(r"to be discussed|under discussion", re.IGNORECASE), "6"),
    (re.compile(r"acc\w*ed", re.IGNORECASE), "1"),
)


def read_decision(observations: str) -> Decision:
    """The decision is a code or a word at the start of a line. Anything else is to check."""
    lines = [line.strip() for line in observations.split("\n")]
    codes = {match[1] for line in lines if (match := _CODE.match(line))}
    if not codes:
        codes = set(_CODE.findall(observations))
    if codes:
        decisions = {CODES[code] for code in codes}
        return decisions.pop() if len(decisions) == 1 else Decision.TO_CHECK
    for line in lines:
        for pattern, code in _WORDS:
            if pattern.match(line):
                return CODES[code]
    return Decision.TO_CHECK


# --- places ------------------------------------------------------------------------------

_SPACES = re.compile(r"[\s\u00a0\u2009\u202f]+")
_OBJECT = re.compile(
    r"\b(tab(?:le|elle)|fig(?:ure|\.)?|bild|formula|formel|equation|eq\.?)s?\s*"
    r"\(?([A-Z]?\.?\d+(?:\.\d+)*)\)?",
    re.IGNORECASE,
)
_CLAUSE = re.compile(r"(?<![\w.(])(?:[A-Z](?:\.\d+)+|\d+(?:\.\d+)*|[A-Z](?=$|\s*\())(?![\w])")
_PARAGRAPH = re.compile(r"\((\d+[a-z]?)\)")
_TITLES = ("foreword", "introduction", "bibliography", "title")
_RANGE = re.compile(r"\((\d+)\)\s*(?:to|-|–)\s*\((\d+)\)")
_WHOLE = re.compile(r"(all|general|-|–)?", re.IGNORECASE)
_EVERYWHERE = re.compile(r"throughout|(whole|entire) (document|text|standard)", re.IGNORECASE)


@dataclass(frozen=True)
class Place:
    targets: tuple[UUID, ...] = ()
    is_certain: bool = False


class PlaceFinder:
    """Finds the nodes meant by the clause and paragraph columns of a comment."""

    def __init__(self, standard: Standard, shift: int = 0):
        """``shift`` is added to the second number of the clauses of the draft: with 1, the
        comments call "4.2.1" what the draft calls 4.1.1."""
        self.standard = standard
        self.sections: dict[str, list[Section]] = {}
        self.titles: dict[UUID, str] = {}
        self.objects: dict[tuple[str, str], list[UUID]] = {}
        for entry in walk(standard):
            node = entry.node
            if isinstance(node, Section):
                self.titles[node.id] = node.title.casefold()
                number = _shifted(node.number, shift)
                self.sections.setdefault(number or node.title.casefold(), []).append(node)
            elif isinstance(node, Article):
                self._index_objects(node)

    def _index_objects(self, article: Article) -> None:
        for line in f"{article.body}\n{article.notes}".split("\n"):
            line = re.sub(r"^((?:Table|Figure)\s[A-Z\d]+)-(?=\d)", r"\1.", line)  # "Table 4-1"
            caption = re.match(r"(Table|Figure)\s([A-Z]?\.?\d+(?:\.\d+)*)", line)
            formula = re.search(r"[$\])\w%] \(([A-Z]?\.?\d+[.-]\d+)\)$", line)
            if formula and re.search(r"(?:ormula|quation) \(\S+$", line):
                formula = None  # a sentence that ends with "see Formula (4.1)"
            key = None
            if caption:
                # "Table 4.2 gives ..." is a sentence, "Table 4.2: ..." is a caption.
                rest = line[caption.end() :].strip()
                if not rest[:1].islower():
                    key = (caption[1].casefold(), caption[2])
            elif formula:
                key = ("formula", formula[1].replace("-", "."))
            if key:
                self.objects.setdefault(key, []).append(article.id)

    def find(self, clause: str, paragraph: str) -> Place:
        clause, paragraph = (_SPACES.sub(" ", text).strip() for text in (clause, paragraph))
        # Some write "04.02.1" for 4.2.1.
        clause, paragraph = (re.sub(r"(?<!\d)0(?=\d)", "", text) for text in (clause, paragraph))
        if _WHOLE.fullmatch(clause) and _WHOLE.fullmatch(paragraph):
            return Place((self.standard.id,), True)
        if _EVERYWHERE.search(f"{clause} {paragraph}"):
            return Place((self.standard.id,), True)
        objects = self._objects(f"{clause} {paragraph}")
        if objects is not None and objects.targets:
            return objects
        place = self._numbered(clause, paragraph)
        if place.targets:
            return Place(place.targets, place.is_certain and objects is None)
        return self._titled(f"{clause} {paragraph}".casefold())

    def _objects(self, text: str) -> Place | None:
        """None if the text names no table, figure or formula."""
        found, missing = [], False
        mentions = _OBJECT.findall(text.replace("-", "."))
        for word, number in mentions:
            kind = {"t": "table", "b": "figure"}.get(word[0].casefold())
            if kind is None:
                kind = "figure" if word.casefold().startswith("fig") else "formula"
            owners = self.objects.get((kind, number), [])
            missing |= len(set(owners)) != 1
            found += owners
        if not mentions:
            return None
        return Place(_unique(found), not missing)

    def _numbered(self, clause: str, paragraph: str) -> Place:
        clause, paragraph = _OBJECT.sub(" ", clause), _OBJECT.sub(" ", paragraph)
        numbers = _CLAUSE.findall(clause)
        if not any(number in self.sections for number in numbers):
            # Some write everything in the second column: "A.4(2)".
            numbers = [n for n in _CLAUSE.findall(paragraph) if "." in n and n in self.sections]
            numbers = numbers or _CLAUSE.findall(clause)
        known = [number for number in numbers if number in self.sections]
        if not known:
            # The clause does not exist in this draft: take the nearest one above it.
            above = [self._parent(number) for number in numbers]
            return Place(_unique(s.id for n in above for s in self.sections.get(n, [])), False)
        certain = len(known) == len(numbers)
        # "6 / 4.2.1": only the most precise clause is meant.
        depth = max(number.count(".") for number in known)
        known = [number for number in known if number.count(".") == depth]
        sections = [section for number in known for section in self.sections[number]]
        certain = certain and len(sections) == len(known)
        written = f"{clause} {paragraph}"
        wanted = _PARAGRAPH.findall(written)
        for first, last in _RANGE.findall(written):
            wanted += [str(n) for n in range(int(first) + 1, int(last))]
        if not wanted and re.fullmatch(r"\d+[a-z]?", paragraph):
            wanted = [paragraph]
        if not wanted:
            return Place(_unique(s.id for s in sections), certain)
        targets = []
        for number in wanted:
            articles = [a for s in sections for a in s.articles if a.number == number]
            certain = certain and len(articles) == 1
            targets += [article.id for article in articles]
        # Better a comment on the clause than one that is lost.
        return Place(_unique(targets or (s.id for s in sections)), certain)

    def _parent(self, number: str) -> str:
        while "." in number:
            number = number.rpartition(".")[0]
            if number in self.sections:
                return number
        return ""

    def _titled(self, text: str) -> Place:
        for title in _TITLES:
            if title in text:
                if title == "title":
                    return Place((self.standard.id,), True)
                found = [
                    s.id for key, group in self.sections.items() if title in key for s in group
                ]
                return Place(_unique(found), len(found) == 1)
        same = [s.id for group in self.sections.values() for s in group]
        same = [i for i in same if self.titles[i] == text.strip()]
        return Place(_unique(same), len(same) == 1)


def _shifted(number: str, shift: int) -> str:
    parts = number.split(".")
    if not shift or len(parts) < 2 or not parts[1].isdigit() or parts[0] == "0":
        return number
    return ".".join([parts[0], str(int(parts[1]) + shift), *parts[2:]])


def _unique(values: Iterable[UUID]) -> tuple[UUID, ...]:
    return tuple(dict.fromkeys(values))


# --- tables ------------------------------------------------------------------------------


def import_comments(path: Path, standard: Standard) -> CommentRound:
    """Read the table and find the places in the standard, which is not changed."""
    found = read_comments(path)
    find_places(found, standard)
    return found


def find_places(group: CommentRound, standard: Standard) -> int:
    """Attach the comments to the standard. Returns the shift of the clause numbers.

    Some drafts number their subclauses 4.0, 4.1 while the comments say 4.1, 4.2. Both ways
    are tried, and the one that explains clearly more comments is taken.
    """
    shifts = [0]
    if any(re.fullmatch(r"[1-9]\d*\.0", n) for n in PlaceFinder(standard).sections):
        shifts.append(1)
    best: tuple[int, int, list[Place]] | None = None
    for shift in shifts:
        finder = PlaceFinder(standard, shift)
        places = [finder.find(c.clause, c.paragraph) for c in group.comments]
        exact = sum(place.is_certain for place in places)
        if best is None or exact > best[0] * 1.2:
            best = (exact, shift, places)
    _, shift, places = best
    for comment, found in zip(group.comments, places, strict=True):
        comment.targets = list(found.targets)
        comment.place_is_certain = found.is_certain
    return shift


def read_comments(path: Path) -> CommentRound:
    """Read the table only. The places still have to be found."""
    if is_pdf(path):
        table = read_tables(path, COLUMNS)
        date = re.search(r"\d{4}-\d\d-\d\d", table.beside)
        saved = table.saved or (date[0] if date else "")
        result = _round(path.stem, date[0] if date else "", saved, _comment_rows(table))
        result.sources = [describe(path, "PDF comment table", saved)]
        return result
    word = read_word(path, Changes.ACCEPTED)
    rows = [
        row
        for block in word.blocks
        if isinstance(block, Table)
        for row in block.rows
        if len(row) == COLUMNS and any(cell.strip() for cell in row)
    ]
    rows = [row for row in rows if not _is_heading(row)]
    date = ""
    for section in open_word(path).sections:
        cells = [c.text for table in section.header.tables for row in table.rows for c in row.cells]
        found = next((m for c in cells if (m := re.search(r"\d{4}-\d\d-\d\d", c))), None)
        if found:
            date = found[0]
            break
    result = _round(path.stem, date, word.saved, rows)
    result.sources = [describe(path, "Word comment table", word.saved)]
    result.take_pictures(word.pictures)
    return result


def _round(title: str, date: str, saved: str, rows: list[list[str]]) -> CommentRound:
    if not rows:
        raise ImportFailed(
            f"No comments were found. The file needs a table with the {COLUMNS} columns of the "
            "CEN and ISO comment template."
        )
    comments = [_comment(row) for row in rows]
    if not any(comment.observations for comment in comments):
        for comment in comments:  # the table was sent out before the committee answered
            comment.decision = Decision.OPEN
    return CommentRound(title=title, date=date, saved=saved, comments=comments)


def is_pdf(path: Path) -> bool:
    return path.suffix.casefold() == ".pdf"


def _comment_rows(table: PdfTables) -> list[list[str]]:
    """The rows below the titles. A ballot result has other tables before them."""
    start = next((i for i, row in enumerate(table.rows) if _is_heading(row)), None)
    if start is None:
        return []
    return [row for row in table.rows[start:] if not _is_heading(row)]


def is_comment_table(document) -> bool:
    """A committee table has its eight titles in the first row or in the page header."""
    tables = [*document.tables[:3]]
    for section in document.sections:
        tables += section.header.tables
    for table in tables:
        for row in table.rows[:3]:
            cells = [cell.text for cell in row.cells]
            if len(cells) == COLUMNS and _is_heading(cells):
                return True
    return False


def _is_heading(row: list[str]) -> bool:
    return "comment" in row[5].casefold() and "change" in row[6].casefold() and len(row[5]) < 30


def _comment(row: list[str]) -> Comment:
    raw, line, clause, paragraph, kind, text, proposal, observations = (c.strip() for c in row)
    label = _label(raw)
    member = re.match(r"[A-Z]{2,}", label)
    return Comment(
        label=label,
        line=line,
        clause=clause,
        paragraph=paragraph,
        kind=kind,
        text=text,
        proposal=proposal,
        observations=observations,
        member=member[0] if member else "",
        decision=read_decision(observations),
    )


def _label(raw: str) -> str:
    """ "GB GB GB -001" becomes "GB-001"."""
    words = raw.split()
    words = [word for i, word in enumerate(words) if i == 0 or word != words[i - 1]]
    return " ".join(words).replace(" -", "-")
