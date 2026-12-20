"""Navigate and edit the tree of a Standard."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID

from normia.core.markup import plain_text
from normia.core.models import Article, Node, Section, Standard


@dataclass(frozen=True)
class Entry:
    node: Node
    parent: Standard | Section | None

    @property
    def siblings(self) -> list:
        if self.parent is None:
            return [self.node]
        if isinstance(self.node, Article):
            return self.parent.articles
        return self.parent.sections

    @property
    def position(self) -> int:
        return next(i for i, node in enumerate(self.siblings) if node.id == self.node.id)


def walk(standard: Standard) -> Iterator[Entry]:
    """Every node in reading order, starting with the standard itself."""

    def below(parent: Standard | Section) -> Iterator[Entry]:
        if isinstance(parent, Section):
            for article in parent.articles:
                yield Entry(article, parent)
        for section in parent.sections:
            yield Entry(section, parent)
            yield from below(section)

    yield Entry(standard, None)
    yield from below(standard)


def find(standard: Standard, node_id: UUID) -> Entry:
    for entry in walk(standard):
        if entry.node.id == node_id:
            return entry
    raise KeyError(node_id)


def reference(entry: Entry) -> str:
    """How people quote the node: "EN 1992-1-1", "8.2.1" or "8.2.1(3)".

    Parts without a number, such as a foreword, are quoted by their title.
    """
    node = entry.node
    if isinstance(node, Standard):
        return node.code
    if isinstance(node, Section):
        return node.number or node.title
    where = entry.parent.number or entry.parent.title
    return f"{where}({node.number})" if node.number else f"{where}, text without number"


def _next_integer(numbers: list[str]) -> int:
    last_parts = (number.rsplit(".", 1)[-1] for number in numbers)
    return max((int(p) for p in last_parts if p.isascii() and p.isdigit()), default=0) + 1


def add_section(parent: Standard | Section, after: Section | None = None) -> Section:
    """Add a section with the next free number, after a sibling or at the end."""
    number = str(_next_integer([s.number for s in parent.sections]))
    if isinstance(parent, Section) and parent.number:
        number = f"{parent.number}.{number}"
    section = Section(number=number)
    _insert(parent.sections, section, after)
    return section


def add_article(parent: Section, after: Article | None = None) -> Article:
    """Add a paragraph with the next free number, after a sibling or at the end."""
    article = Article(number=str(_next_integer([a.number for a in parent.articles])))
    _insert(parent.articles, article, after)
    return article


def _insert(siblings: list, node: Node, after: Node | None) -> None:
    if after is None:
        siblings.append(node)
        return
    position = next(i for i, sibling in enumerate(siblings) if sibling.id == after.id)
    siblings.insert(position + 1, node)


def remove(entry: Entry) -> None:
    if entry.parent is None:
        raise ValueError("the standard itself cannot be removed")
    del entry.siblings[entry.position]


def can_move(entry: Entry, offset: int) -> bool:
    return 0 <= entry.position + offset < len(entry.siblings)


def move(entry: Entry, offset: int) -> None:
    """Move among siblings. Numbers stay as they are: other texts may quote them."""
    if not can_move(entry, offset):
        raise ValueError("cannot move further")
    siblings, position = entry.siblings, entry.position
    siblings.insert(position + offset, siblings.pop(position))


def matches(entry: Entry, query: str) -> bool:
    """True if every word of the query occurs somewhere in the node."""
    node = entry.node
    if isinstance(node, Article):
        fields = [node.title, node.body, node.notes, node.rationale, *node.tags]
    else:
        fields = [node.title]
    text = "\n".join([reference(entry), *fields])
    text = f"{text}\n{plain_text(text)}".casefold()  # so that "TEd" finds "$T_{Ed}$"
    return all(word in text for word in query.casefold().split())
