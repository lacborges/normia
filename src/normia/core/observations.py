"""Follow-up of a standard: what was noticed about it and what should be done."""

from __future__ import annotations

from collections import Counter
from uuid import UUID

from normia.core.comments import ids_inside
from normia.core.models import (
    Article,
    Comment,
    CommentRound,
    Decision,
    Kind,
    Observation,
    Proposal,
    Purpose,
    Standard,
    State,
)
from normia.core.outline import Entry, find, walk

ACTIVE = (State.OPEN, State.DISCUSSION)


def observations_in(
    standard: Standard,
    node_id: UUID,
    purpose: Purpose | None = None,
    active_only: bool = False,
) -> list[Observation]:
    """Observations on the node and on everything inside it."""
    found = [
        o
        for o in standard.observations
        if (purpose is None or o.purpose is purpose) and (not active_only or o.state in ACTIVE)
    ]
    if node_id == standard.id:
        return found
    inside = ids_inside(find(standard, node_id).node)
    return [o for o in found if inside.intersection(o.targets)]


def count_active(standard: Standard) -> Counter[UUID]:
    """Open observations on each node, including everything inside it."""
    above = {e.node.id: e.parent.id if e.parent else None for e in walk(standard)}
    counts: Counter[UUID] = Counter()
    for observation in standard.observations:
        if observation.state not in ACTIVE:
            continue
        reached = {standard.id}
        for target in observation.targets:
            node_id: UUID | None = target
            while node_id is not None:
                reached.add(node_id)
                node_id = above.get(node_id)
        counts.update(reached)
    return counts


def new_observation(standard: Standard, node_id: UUID, date: str) -> Observation:
    """The author is usually the same person as for the last one."""
    author = next((o.author for o in reversed(standard.observations) if not o.comment_id), "")
    targets = [] if node_id == standard.id else [node_id]
    observation = Observation(author=author, date=date, targets=targets)
    standard.observations.append(observation)
    return observation


def observation_of(standard: Standard, comment: Comment) -> Observation | None:
    return next((o for o in standard.observations if o.comment_id == comment.id), None)


def from_comment(standard: Standard, comment: Comment, group: CommentRound) -> Observation:
    """Keep a comment for later. A refused one is taken as a need for the 3rd generation."""
    existing = {entry.node.id for entry in walk(standard)}
    refused = comment.decision is Decision.REFUSED
    text = comment.text
    if comment.proposal:
        text += f"\n\nProposed change: {comment.proposal}"
    if comment.observations:
        text += f"\n\nDecision of the committee ({comment.decision}): {comment.observations}"
    observation = Observation(
        kind=Kind.NEED if refused else Kind.QUESTION,
        purpose=Purpose.THIRD_GENERATION if refused else Purpose.UNDECIDED,
        text=text,
        author=comment.member,
        date=group.date,
        source=f"Comment {comment.label}, {group.title}".strip(", "),
        targets=[t for t in comment.targets if t in existing and t != standard.id],
        comment_id=comment.id,
    )
    standard.observations.append(observation)
    return observation


def target_article(standard: Standard, observation: Observation) -> Article | None:
    """The article a new wording is for. It needs exactly one."""
    if len(observation.targets) != 1:
        return None
    for entry in walk(standard):
        if entry.node.id == observation.targets[0] and isinstance(entry.node, Article):
            return entry.node
    return None


def propose(observation: Observation, article: Article, body: str, notes: str) -> None:
    """Keep the new wording, or forget the proposal if nothing is different."""
    observation.applied = ""
    if (body, notes) == (article.body, article.notes):
        observation.proposal = None
        return
    observation.proposal = Proposal(
        old_body=article.body, old_notes=article.notes, body=body, notes=notes
    )


def is_outdated(observation: Observation, article: Article | None) -> bool:
    """The text was changed after the proposal was written."""
    proposal = observation.proposal
    if proposal is None or article is None or observation.applied:
        return False
    return (proposal.old_body, proposal.old_notes) != (article.body, article.notes)


def in_reading_order(
    standard: Standard, observations: list[Observation]
) -> list[tuple[Entry, Observation]]:
    """Each observation with its first place. Those on the whole document come first."""
    entries = {entry.node.id: (i, entry) for i, entry in enumerate(walk(standard))}
    start = entries[standard.id]
    placed = [
        (min((entries[t] for t in o.targets if t in entries), key=lambda e: e[0], default=start), o)
        for o in observations
    ]
    placed.sort(key=lambda item: item[0][0])
    return [(entry, observation) for (_, entry), observation in placed]
