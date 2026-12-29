"""National annexes: the choices of each country, linked to the articles of the standard."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID

from normia.core.baselines import node_text
from normia.core.comments import ids_inside
from normia.core.models import (
    Article,
    Choice,
    NationalAnnex,
    NationalChoice,
    Section,
    Standard,
)
from normia.core.outline import Entry, reference, walk

FOR_ARTICLES = (Choice.UNDECIDED, Choice.RECOMMENDED, Choice.NATIONAL, Choice.INFORMATION)
FOR_ANNEXES = (
    Choice.UNDECIDED,
    Choice.NORMATIVE,
    Choice.INFORMATIVE,
    Choice.NOT_APPLICABLE,
    Choice.INFORMATION,
)

_NATIONAL = re.compile(r"national\s+(?:annex|choice)", re.IGNORECASE)
_APPLICATION = re.compile(r"application of this (?:informative )?annex", re.IGNORECASE)


# --- places open to national choice ------------------------------------------------------


def find_open_points(standard: Standard) -> int:
    """Mark what the text leaves to the countries. Returns the number of new marks.

    These are the numbered articles that mention the national annex, and the informative
    annexes. Nothing is unmarked, because the user may have added marks.
    """
    found = 0
    for entry in walk(standard):
        node = entry.node
        if isinstance(node, Section):
            is_open = isinstance(entry.parent, Standard) and bool(
                re.search(r"\(informative\)", node.title, re.IGNORECASE)
            )
        elif isinstance(node, Article):
            text = f"{node.body}\n{node.notes}"
            # The introduction (0.x) only explains what a national annex is.
            in_text = bool(node.number) and not entry.parent.number.startswith("0")
            mentions = bool(_NATIONAL.search(text)) and not _APPLICATION.search(text)
            is_open = in_text and mentions
        else:
            continue
        if is_open and not node.national_choice:
            node.national_choice = True
            found += 1
    return found


def open_points(standard: Standard) -> list[Entry]:
    return [e for e in walk(standard) if getattr(e.node, "national_choice", False)]


# --- choices -----------------------------------------------------------------------------


def add_annex(standard: Standard, country: str) -> NationalAnnex:
    if not open_points(standard):
        find_open_points(standard)
    annex = NationalAnnex(country=country, code=f"{standard.code}/NA".strip("/"))
    standard.national_annexes.append(annex)
    standard.national_annexes.sort(key=lambda a: a.country)
    return annex


def choice_of(annex: NationalAnnex, node_id: UUID) -> NationalChoice | None:
    return next((c for c in annex.choices if c.target == node_id), None)


def parent_text(node: Section | Article) -> str:
    """The text a choice depends on. For a whole annex a short fingerprint is enough."""
    if isinstance(node, Article):
        return node_text(node)
    parts, stack = [], [node]
    while stack:
        current = stack.pop()
        parts.append(node_text(current))
        if isinstance(current, Section):
            stack += [*reversed(current.sections), *reversed(current.articles)]
    return "sha256:" + hashlib.sha256("\n\n".join(parts).encode()).hexdigest()


def set_choice(
    annex: NationalAnnex, entry: Entry, choice: Choice, text: str, rationale: str
) -> NationalChoice:
    """Write what the country decided. The text of the standard is remembered with it."""
    found = choice_of(annex, entry.node.id)
    if found is None:
        found = NationalChoice(target=entry.node.id)
        annex.choices.append(found)
    if not found.parent_text or found.choice is Choice.UNDECIDED or found.choice is not choice:
        confirm(found, entry)
    found.choice, found.text, found.rationale = choice, text, rationale
    return found


def confirm(choice: NationalChoice, entry: Entry) -> None:
    """The choice is right for the present text of the standard."""
    choice.parent_text = parent_text(entry.node)
    choice.parent_reference = reference(entry)


def is_outdated(choice: NationalChoice, node: Section | Article | None) -> bool:
    """The standard was changed after the country had decided."""
    if node is None:
        return True
    return choice.choice is not Choice.UNDECIDED and choice.parent_text != parent_text(node)


@dataclass(frozen=True)
class Row:
    """One country and one place of the standard."""

    annex: NationalAnnex
    entry: Entry | None  # None: the place does not exist any more
    choice: NationalChoice | None

    @property
    def place(self) -> str:
        if self.entry is None:
            return f"gone, was {self.choice.parent_reference}"
        return reference(self.entry)

    @property
    def status(self) -> Choice:
        return self.choice.choice if self.choice else Choice.UNDECIDED

    @property
    def must_be_checked(self) -> bool:
        node = self.entry.node if self.entry else None
        return self.choice is not None and is_outdated(self.choice, node)


def rows(standard: Standard, node_id: UUID, country: NationalAnnex | None = None) -> list[Row]:
    """Open points and choices in a part of the standard, in reading order."""
    annexes = [country] if country else standard.national_annexes
    entries = list(walk(standard))
    node = next(e.node for e in entries if e.node.id == node_id)
    inside = ids_inside(node)
    result = []
    for entry in entries:
        if entry.node.id not in inside or isinstance(entry.node, Standard):
            continue
        for annex in annexes:
            choice = choice_of(annex, entry.node.id)
            if choice or entry.node.national_choice:
                result.append(Row(annex, entry, choice))
    if isinstance(node, Standard):
        existing = {entry.node.id for entry in entries}
        for annex in annexes:
            gone = (c for c in annex.choices if c.target not in existing)
            result += [Row(annex, None, choice) for choice in gone]
    return result


# --- exchange with the countries ---------------------------------------------------------


def copy_for_country(standard: Standard, annex: NationalAnnex) -> Standard:
    """The standard with one annex, without anything internal or from other countries."""
    copy = standard.model_copy(deep=True)
    copy.baselines = []
    copy.comment_rounds = []
    copy.observations = []
    copy.causes = []
    copy.version_note = ""
    copy.source = None  # the files of the committee are not the country's concern
    copy.national_annexes = [a for a in copy.national_annexes if a.id == annex.id]
    for entry in walk(copy):
        if isinstance(entry.node, Article):
            entry.node.rationale = ""
            entry.node.tags = []
    return copy


class OtherStandard(Exception):
    """The file belongs to another standard."""


@dataclass(frozen=True)
class Returned:
    """An annex that came back from a country, compared with the one we have."""

    annex: NationalAnnex
    present: NationalAnnex | None
    differences: list[str]


def compare_returned(standard: Standard, other: Standard) -> list[Returned]:
    if other.id != standard.id:
        raise OtherStandard(f"This file belongs to another document: {other.code} {other.title}")
    names = {entry.node.id: reference(entry) for entry in walk(standard)}
    result = []
    for annex in other.national_annexes:
        present = next((a for a in standard.national_annexes if a.id == annex.id), None)
        differences = []
        if present:
            for field, name in (
                ("code", "Code"),
                ("title", "Title"),
                ("edition", "Edition"),
                ("introduction", "Introduction"),
            ):
                if getattr(annex, field) != getattr(present, field):
                    differences.append(name)
        targets = dict.fromkeys(c.target for a in (annex, present) if a for c in a.choices)
        for target in targets:
            new = choice_of(annex, target)
            old = choice_of(present, target) if present else None
            if new != old:
                before = old.choice if old else Choice.UNDECIDED
                after = new.choice if new else "removed"
                place = names.get(target) or (new or old).parent_reference
                change = "text changed" if before == after else f"{before} → {after}"
                differences.append(f"{place}: {change}")
        result.append(Returned(annex, present, differences))
    return result


def accept_returned(standard: Standard, other: Standard, returned: Returned) -> None:
    annexes = [a for a in standard.national_annexes if a.id != returned.annex.id]
    annexes.append(returned.annex.model_copy(deep=True))
    standard.national_annexes = sorted(annexes, key=lambda a: a.country)
    standard.pictures = {**other.pictures, **standard.pictures}
