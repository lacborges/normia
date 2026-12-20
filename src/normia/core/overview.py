"""What is left to do in a document."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum

from normia.core.annexes import rows
from normia.core.baselines import changes
from normia.core.checks import check_numbering
from normia.core.comments import (
    View,
    all_comments,
    comments_in,
    count_comments,
    ids_inside,
    without_effect,
)
from normia.core.drafting import ready_to_apply
from normia.core.importing.draft import CHECK_TAG
from normia.core.models import Article, Choice, Decision, Section, Standard
from normia.core.observations import count_active, is_outdated, target_article
from normia.core.outline import walk


class Task(Enum):
    """The order is the order on the screen."""

    IMPORT = "Paragraphs to compare with the source after the import"
    NUMBERING = "Numbering issues"
    PLACES = "Comments whose place must be checked"
    DECISIONS = "Comments whose decision is not clear"
    OPEN_COMMENTS = "Comments that are still open"
    NO_EFFECT = "Accepted comments without a change of the text"
    OBSERVATIONS = "Open observations"
    TO_APPLY = "Settled proposals that are not in the text yet"
    PROPOSALS = "Proposed texts to check, because the standard was changed"
    CHOICES = "National choices to make"
    CHOICES_TO_CHECK = "National choices to check, because the standard was changed"


def tasks(standard: Standard) -> dict[Task, int]:
    """Only what there is to do, so an empty result means that everything is settled."""
    choices = rows(standard, standard.id) if standard.national_annexes else []
    found = {
        Task.IMPORT: sum(
            isinstance(e.node, Article) and CHECK_TAG in e.node.tags for e in walk(standard)
        ),
        Task.NUMBERING: len(check_numbering(standard)),
        Task.PLACES: len(comments_in(standard, standard.id, View.PLACE_TO_CHECK)),
        Task.DECISIONS: len(comments_in(standard, standard.id, View.DECISION_TO_CHECK)),
        Task.OPEN_COMMENTS: len(comments_in(standard, standard.id, View.OPEN)),
        Task.OBSERVATIONS: count_active(standard)[standard.id],
        Task.NO_EFFECT: len(without_effect(standard)),
        Task.TO_APPLY: len(ready_to_apply(standard)),
        Task.PROPOSALS: sum(
            is_outdated(o, target_article(standard, o)) for o in standard.observations
        ),
        Task.CHOICES: sum(row.status is Choice.UNDECIDED for row in choices),
        Task.CHOICES_TO_CHECK: sum(row.must_be_checked for row in choices),
    }
    return {task: count for task, count in found.items() if count}


@dataclass(frozen=True)
class ClauseSummary:
    section: Section
    comments: int
    open_comments: int  # open, or with an unclear decision
    observations: int
    changed: int  # since the version before


def by_clause(standard: Standard) -> list[ClauseSummary]:
    comments = count_comments(standard)
    observations = count_active(standard)
    unsettled = [
        c for c in all_comments(standard) if c.decision in (Decision.OPEN, Decision.TO_CHECK)
    ]
    changed = set()
    if standard.baselines:
        changed = {c.node_id for c in changes(standard, None, standard.baselines[-1])}
    result = []
    for section in standard.sections:
        inside = ids_inside(section)
        result.append(
            ClauseSummary(
                section,
                comments[section.id],
                sum(bool(inside.intersection(c.targets)) for c in unsettled),
                observations[section.id],
                len(changed & inside),
            )
        )
    return result


def by_member(standard: Standard) -> dict[str, Counter[Decision]]:
    """The decisions on the comments of each member body, the most active one first."""
    result: dict[str, Counter[Decision]] = {}
    for comment in all_comments(standard):
        result.setdefault(comment.member or "?", Counter())[comment.decision] += 1
    return dict(sorted(result.items(), key=lambda item: (-item[1].total(), item[0])))
