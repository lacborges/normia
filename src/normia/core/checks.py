"""Numbering checks. They inform, they never prevent saving."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from uuid import UUID

from normia.core.models import Article, Section, Standard
from normia.core.outline import reference, walk


@dataclass(frozen=True)
class Issue:
    node_id: UUID
    message: str


def _may_lack_number(node: Section | Article, parent: Standard | Section) -> bool:
    """Forewords have a title only, and definitions are a single text below a number."""
    if isinstance(node, Section):
        return isinstance(parent, Standard) and bool(node.title)
    return len(parent.articles) == 1


def check_numbering(standard: Standard) -> list[Issue]:
    entries = [entry for entry in walk(standard) if entry.parent is not None]
    uses = Counter(reference(entry) for entry in entries)
    issues = []
    for entry in entries:
        node, parent, quoted = entry.node, entry.parent, reference(entry)
        is_section = isinstance(node, Section)
        if not node.number and _may_lack_number(node, parent):
            continue
        if not node.number:
            what = "Section" if is_section else "Article"
            where = getattr(parent, "number", "") or "the document"
            issues.append(Issue(node.id, f"{what} without a number in {where}"))
            continue
        if uses[quoted] > 1:
            issues.append(Issue(node.id, f"{quoted} is used {uses[quoted]} times"))
        if is_section and isinstance(parent, Section) and parent.number:
            if not node.number.startswith(parent.number + "."):
                issues.append(Issue(node.id, f"{quoted} does not belong under {parent.number}"))
    return issues
