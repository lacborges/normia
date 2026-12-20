"""Comments of a standard: which ones belong to a node, and where they still have to go."""

from __future__ import annotations

from collections import Counter
from enum import StrEnum
from uuid import UUID

from normia.core.models import Comment, Decision, Node, Section, Standard
from normia.core.outline import find, walk


class View(StrEnum):
    ALL = "All comments"
    ACCEPTED = "Accepted"
    PARTLY_ACCEPTED = "Partly accepted"
    REFUSED = "Refused"
    OPEN = "Open"
    DECISION_TO_CHECK = "Decision to check"
    PLACE_TO_CHECK = "Place to check (whole document)"


_DECISIONS = {
    View.ACCEPTED: Decision.ACCEPTED,
    View.PARTLY_ACCEPTED: Decision.PARTLY_ACCEPTED,
    View.REFUSED: Decision.REFUSED,
    View.OPEN: Decision.OPEN,
    View.DECISION_TO_CHECK: Decision.TO_CHECK,
}


def all_comments(standard: Standard) -> list[Comment]:
    return [comment for group in standard.comment_rounds for comment in group.comments]


def _ids_inside(node: Node) -> set[UUID]:
    ids, stack = set(), [node]
    while stack:
        current = stack.pop()
        ids.add(current.id)
        if isinstance(current, Standard | Section):
            stack += current.sections
        if isinstance(current, Section):
            stack += current.articles
    return ids


def comments_in(standard: Standard, node_id: UUID, view: View = View.ALL) -> list[Comment]:
    """Comments on the node and on everything inside it."""
    comments = all_comments(standard)
    if view is View.PLACE_TO_CHECK:
        return [c for c in comments if not c.place_is_certain]
    if view in _DECISIONS:
        comments = [c for c in comments if c.decision is _DECISIONS[view]]
    if node_id == standard.id:
        return comments  # including those without a place
    inside = _ids_inside(find(standard, node_id).node)
    return [c for c in comments if inside.intersection(c.targets)]


def count_comments(standard: Standard) -> Counter[UUID]:
    """Number of comments on each node, including everything inside it."""
    above = {e.node.id: e.parent.id if e.parent else None for e in walk(standard)}
    counts: Counter[UUID] = Counter()
    for comment in all_comments(standard):
        reached = {standard.id}
        for target in comment.targets:
            node_id: UUID | None = target
            while node_id is not None:
                reached.add(node_id)
                node_id = above.get(node_id)
        counts.update(reached)
    return counts


def place(comment: Comment, node_id: UUID) -> None:
    comment.targets = [node_id]
    comment.place_is_certain = True


def release_lost_places(standard: Standard) -> None:
    """After a deletion, comments on the deleted text have to be placed again."""
    existing = {entry.node.id for entry in walk(standard)}
    for comment in all_comments(standard):
        kept = [target for target in comment.targets if target in existing]
        if kept != comment.targets:
            comment.targets = kept
            comment.place_is_certain = False
