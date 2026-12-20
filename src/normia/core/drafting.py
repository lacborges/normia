"""From a comment to a changed text: apply proposals and keep the reason of each change."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from normia.core.comments import all_comments
from normia.core.models import (
    Baseline,
    Cause,
    Comment,
    Decision,
    Observation,
    Standard,
    State,
)
from normia.core.observations import is_outdated, target_article

ACCEPTED = (Decision.ACCEPTED, Decision.PARTLY_ACCEPTED)


# --- reasons of changes ------------------------------------------------------------------


def cause_of(standard: Standard, node_id: UUID, version: Baseline | None) -> Cause | None:
    version_id = version.id if version else None
    return next(
        (c for c in standard.causes if c.node_id == node_id and c.version_id == version_id), None
    )


def set_cause(
    standard: Standard,
    node_id: UUID,
    version: Baseline | None,
    comments: list[UUID],
    observations: list[UUID],
    note: str,
) -> None:
    """Say why a part was changed in a version. Without any reason the entry is removed."""
    found = cause_of(standard, node_id, version)
    if found is None:
        found = Cause(node_id=node_id, version_id=version.id if version else None)
        standard.causes.append(found)
    found.comments, found.observations, found.note = comments, observations, note
    if not (comments or observations or note.strip()):
        standard.causes[:] = [c for c in standard.causes if c is not found]


@dataclass
class Reasons:
    """What is linked to a change, and what could be."""

    comments: list[Comment] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    note: str = ""
    possible_comments: list[Comment] = field(default_factory=list)
    possible_observations: list[Observation] = field(default_factory=list)

    @property
    def is_linked(self) -> bool:
        return bool(self.comments or self.observations or self.note)


def reasons(
    standard: Standard, node_id: UUID, version: Baseline | None, before: Baseline
) -> Reasons:
    """Possible reasons are the comments on the same paragraph in the version before."""
    cause = cause_of(standard, node_id, version)
    linked = set(cause.comments + cause.observations) if cause else set()
    result = Reasons(note=cause.note if cause else "")
    on_before = {
        comment.id
        for group in standard.comment_rounds
        if group.baseline_id == before.id
        for comment in group.comments
        if node_id in comment.targets
    }
    for comment in all_comments(standard):
        if comment.id in linked:
            result.comments.append(comment)
        elif comment.id in on_before:
            result.possible_comments.append(comment)
    # Accepted comments are the likely reasons, so they come first.
    result.possible_comments.sort(key=lambda c: c.decision not in ACCEPTED)
    for observation in standard.observations:
        if observation.id in linked:
            result.observations.append(observation)
        elif node_id in observation.targets and version is None:
            result.possible_observations.append(observation)
    return result


def effects(standard: Standard, comment: Comment) -> list[tuple[str, UUID]]:
    """The versions in which the comment changed the text, with the changed part."""
    names = {baseline.id: baseline.title for baseline in standard.baselines}
    return [
        (names.get(cause.version_id, standard.version or "current text"), cause.node_id)
        for cause in standard.causes
        if comment.id in cause.comments
    ]


# --- proposals ---------------------------------------------------------------------------


def can_apply(standard: Standard, observation: Observation) -> bool:
    return (
        observation.proposal is not None
        and not observation.applied
        and target_article(standard, observation) is not None
    )


def apply_proposal(standard: Standard, observation: Observation, date: str) -> None:
    """Put the proposed wording into the text, and remember what it came from.

    The proposal is kept with the old text, so that it still appears in the corrigendum.
    """
    article = target_article(standard, observation)
    proposal = observation.proposal
    if article is None or proposal is None:
        raise ValueError("there is nothing to apply")
    proposal.old_body, proposal.old_notes = article.body, article.notes
    article.body, article.notes = proposal.body, proposal.notes
    observation.applied = date
    observation.state = State.SETTLED
    cause = cause_of(standard, article.id, None) or Cause(node_id=article.id)
    comments = list(cause.comments)
    if observation.comment_id and observation.comment_id not in comments:
        comments.append(observation.comment_id)
    observations = [*(o for o in cause.observations if o != observation.id), observation.id]
    set_cause(standard, article.id, None, comments, observations, cause.note)


def ready_to_apply(standard: Standard) -> list[Observation]:
    """Settled proposals that are not in the text yet and still fit to it."""
    return [
        o
        for o in standard.observations
        if o.state is State.SETTLED
        and can_apply(standard, o)
        and not is_outdated(o, target_article(standard, o))
    ]


def apply_all(standard: Standard, date: str) -> int:
    """Two proposals for one article: the second one is outdated by the first and stays."""
    count = 0
    while ready := ready_to_apply(standard):
        apply_proposal(standard, ready[0], date)
        count += 1
    return count
