"""Comments of a standard: which ones belong to a node, and where they still have to go."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from normia.core.baselines import ChangeKind, as_standard, changes, node_text
from normia.core.markup import plain_text
from normia.core.models import (
    Baseline,
    Comment,
    CommentRound,
    Decision,
    EarlierDecision,
    Node,
    Section,
    Standard,
)
from normia.core.outline import find, walk
from normia.core.pictures import LINK


class View(StrEnum):
    ALL = "All comments"
    ACCEPTED = "Accepted"
    PARTLY_ACCEPTED = "Partly accepted"
    REFUSED = "Refused"
    OPEN = "Open"
    DECISION_TO_CHECK = "Decision to check"
    PLACE_TO_CHECK = "Place to check (whole document)"
    TEXT_GONE = "On text that is gone (whole document)"
    NO_EFFECT = "Accepted, but the text is unchanged (whole document)"


WHOLE_DOCUMENT = (View.PLACE_TO_CHECK, View.TEXT_GONE, View.NO_EFFECT)


_DECISIONS = {
    View.ACCEPTED: Decision.ACCEPTED,
    View.PARTLY_ACCEPTED: Decision.PARTLY_ACCEPTED,
    View.REFUSED: Decision.REFUSED,
    View.OPEN: Decision.OPEN,
    View.DECISION_TO_CHECK: Decision.TO_CHECK,
}


def all_comments(standard: Standard) -> list[Comment]:
    return [comment for group in standard.comment_rounds for comment in group.comments]


def ids_inside(node: Node) -> set[UUID]:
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
    if view is View.TEXT_GONE:
        existing = {entry.node.id for entry in walk(standard)}
        return [c for c in comments if c.targets and not existing.intersection(c.targets)]
    if view is View.NO_EFFECT:
        return without_effect(standard)
    if view in _DECISIONS:
        comments = [c for c in comments if c.decision is _DECISIONS[view]]
    if node_id == standard.id:
        return comments  # including those without a place
    inside = ids_inside(find(standard, node_id).node)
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


def without_effect(standard: Standard) -> list[Comment]:
    """Accepted comments whose paragraph is the same in the next version.

    Comments on the current text are to be worked on until a change is linked to them.
    """
    linked = {comment for cause in standard.causes for comment in cause.comments}
    order = [*standard.baselines, None]
    result = []
    for group in standard.comment_rounds:
        position = next((i for i, b in enumerate(order) if b and b.id == group.baseline_id), None)
        changed: set[UUID] = set()
        if position is not None:
            found = changes(standard, order[position + 1], order[position])
            changed = {c.node_id for c in found if c.kind is not ChangeKind.RENUMBERED}
        then = as_standard(standard, order[position] if position is not None else None)
        nodes = {entry.node.id: entry.node for entry in walk(then)}
        for comment in group.comments:
            accepted = comment.decision in (Decision.ACCEPTED, Decision.PARTLY_ACCEPTED)
            if not accepted or comment.id in linked:
                continue
            inside = set().union(*(ids_inside(nodes[t]) for t in comment.targets if t in nodes))
            if not changed & inside:
                result.append(comment)
    return result


def place(comment: Comment, node_id: UUID) -> None:
    comment.targets = [node_id]
    comment.place_is_certain = True


def release_lost_places(standard: Standard) -> None:
    """After a deletion, comments and observations on the deleted text lose their place.

    Comments on an earlier draft keep their place: the text still exists there.
    """
    existing = {entry.node.id for entry in walk(standard)}
    for observation in standard.observations:
        kept = [target for target in observation.targets if target in existing]
        if kept != observation.targets:
            observation.targets = kept
    current = [group for group in standard.comment_rounds if group.baseline_id is None]
    for comment in [comment for group in current for comment in group.comments]:
        kept = [target for target in comment.targets if target in existing]
        if kept != comment.targets:
            comment.targets = kept
            comment.place_is_certain = False


def round_of(standard: Standard, comment: Comment) -> CommentRound | None:
    for group in standard.comment_rounds:
        if any(other is comment for other in group.comments):
            return group
    return None


# --- which draft a table is about --------------------------------------------------------

_QUOTE = re.compile(r"[“„\"‘]([^”“\"„’]{12,200})[”“\"’]")


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", plain_text(text)).casefold()


def suggest_draft(standard: Standard, group: CommentRound) -> list[tuple[Baseline | None, int]]:
    """The drafts with the number of passages quoted by the comments, the best one first.

    None stands for the current text, which wins when the numbers are equal.
    """
    quotes = {_letters(q) for c in group.comments for q in _QUOTE.findall(c.text)}
    quotes = {quote for quote in quotes if len(quote) >= 12}
    result = []
    for baseline in [None, *reversed(standard.baselines)]:
        entries = walk(as_standard(standard, baseline))
        text = "\n".join(_letters(node_text(entry.node)) for entry in entries)
        result.append((baseline, sum(quote in text for quote in quotes)))
    return sorted(result, key=lambda found: -found[1])


# --- successive copies of a table --------------------------------------------------------


@dataclass
class Update:
    """What another copy of a known table changed."""

    group: CommentRound
    is_older: bool
    changed: list[Comment]
    added: list[Comment]


def _key(comment: Comment) -> str:
    return _letters(comment.text) or _letters(comment.label)


def find_same_round(standard: Standard, copy: CommentRound) -> CommentRound | None:
    """The round that holds most of the comments of this table, if there is one."""
    wanted = {_key(comment) for comment in copy.comments}
    for group in standard.comment_rounds:
        known = {_key(comment) for comment in group.comments}
        if len(wanted & known) >= 0.6 * max(len(wanted), len(known)):
            return group
    return None


def add_round(standard: Standard, group: CommentRound) -> None:
    standard.comment_rounds.append(group)
    standard.comment_rounds.sort(key=lambda g: g.date)
    group.give_pictures(standard)


def _take_better_text(mine: Comment, other: Comment) -> None:
    """Formulas and pictures are lost in a PDF table. The Word copy of it still has them."""
    for name in ("text", "proposal"):
        old, new = getattr(mine, name), getattr(other, name)
        if _richness(new) > _richness(old):
            setattr(mine, name, new)


def _richness(text: str) -> int:
    return text.count("$") + len(LINK.findall(text))


def update_round(standard: Standard, group: CommentRound, copy: CommentRound) -> Update:
    """Merge another copy of the same table. Earlier decisions go to the history.

    ``copy.comments`` that are new are added without a place.
    """
    is_older = bool(copy.saved and group.saved and copy.saved < group.saved)
    known = {(comment.label, _key(comment)): comment for comment in group.comments}
    by_text = {_key(comment): comment for comment in reversed(group.comments)}
    by_label = {comment.label: comment for comment in group.comments if comment.label}
    update = Update(group, is_older, [], [])
    met: set[UUID] = set()
    for other in copy.comments:
        mine = known.get((other.label, _key(other))) or by_text.get(_key(other))
        mine = mine or by_label.get(other.label)
        if mine is None or mine.id in met:
            update.added.append(other)
            continue
        met.add(mine.id)
        _take_better_text(mine, other)
        if _is_unanswered(other):
            continue  # the table as it was sent out
        if _same_decision(mine, other) or any(_same_decision(h, other) for h in mine.history):
            continue
        update.changed.append(mine)
        if is_older and not _is_unanswered(mine):
            record = _record(other, copy)
            mine.history = sorted([*mine.history, record], key=lambda h: h.date)
        else:
            if not _is_unanswered(mine):
                mine.history = [*mine.history, _record(mine, group)]
            mine.decision = other.decision
            mine.observations = other.observations
    group.comments.extend(update.added)
    group.sources = [*group.sources, *copy.sources]
    copy.give_pictures(standard)
    if not is_older:
        group.title, group.date, group.saved = copy.title, copy.date, copy.saved
    return update


def _is_unanswered(comment: Comment) -> bool:
    nothing = comment.decision in (Decision.OPEN, Decision.TO_CHECK)
    return nothing and not comment.observations.strip()


def _same_decision(first: Comment | EarlierDecision, second: Comment) -> bool:
    return " ".join(first.observations.split()) == " ".join(second.observations.split())


def _record(comment: Comment, group: CommentRound) -> EarlierDecision:
    return EarlierDecision(
        decision=comment.decision,
        observations=comment.observations,
        source=group.title,
        date=group.saved,
    )
