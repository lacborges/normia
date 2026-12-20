"""Import a set of files at once: several versions of a text and their comment tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from normia.core.baselines import Comparison, add_newer_version, as_standard, baseline_of
from normia.core.comments import add_round, find_same_round, suggest_draft, update_round
from normia.core.importing.comments import (
    find_places,
    is_comment_table,
    is_pdf,
    read_comments,
)
from normia.core.importing.draft import Remark, import_draft
from normia.core.importing.word import Changes, ImportFailed, count_changes, open_word
from normia.core.models import Baseline, CommentRound, Decision, Standard


@dataclass
class WordSource:
    """A file as the user sees it before the import."""

    path: Path
    is_comments: bool
    saved: str  # when the file was last saved
    tracked_changes: int
    name: str
    changes: Changes = Changes.ORIGINAL


def inspect(path: Path) -> WordSource:
    """Find out what a file is, from its content."""
    if is_pdf(path):
        try:
            saved = read_comments(path).saved
        except ImportFailed as error:
            raise ImportFailed(f"{error} Drafts can only be imported from Word so far.") from error
        return WordSource(path, True, saved, 0, path.stem)
    document = open_word(path)
    saved = document.core_properties.modified
    return WordSource(
        path=path,
        is_comments=is_comment_table(document),
        saved=saved.strftime("%Y-%m-%d %H:%M") if saved else "",
        tracked_changes=count_changes(document),
        name=path.stem,
    )


@dataclass
class BatchResult:
    standard: Standard
    remarks: list[Remark] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


def _choose(standard: Standard, group: CommentRound) -> Baseline | None:
    """The version with the most quoted passages. Without quotes, the last one before the table."""
    baseline, quotes = suggest_draft(standard, group)[0]
    if quotes:
        return baseline
    if standard.version_date and standard.version_date <= group.saved:
        return None
    before = [b for b in standard.baselines if b.date and b.date <= group.saved]
    return before[-1] if before else None


def import_all(sources: list[WordSource]) -> BatchResult:
    """The versions are put in the order in which the files were saved."""
    versions = sorted((s for s in sources if not s.is_comments), key=lambda s: s.saved)
    tables = sorted((s for s in sources if s.is_comments), key=lambda s: s.saved)
    if not versions:
        raise ValueError("at least one version of the text is needed")
    result: BatchResult | None = None
    for source in versions:
        draft = import_draft(source.path, source.changes)
        if result is None:
            standard = draft.standard
            standard.version, standard.version_date = source.name, draft.saved
            result = BatchResult(standard)
            result.messages.append(f"{source.name}: first version")
        else:
            before = standard.version
            found: Comparison = add_newer_version(
                standard, draft.standard, source.name, draft.saved, before
            )
            result.messages.append(
                f"{source.name}: {len(found.matches)} paragraphs recognised, "
                f"{len(found.without_match)} new"
            )
        result.remarks = draft.remarks  # those of the current text
    for source in tables:
        _add_table(result, source)
    return result


def _add_table(result: BatchResult, source: WordSource) -> None:
    standard = result.standard
    group = read_comments(source.path)
    same = find_same_round(standard, group)
    if same is not None:
        update = update_round(standard, same, group)
        if update.added:
            extra = CommentRound(comments=update.added)
            find_places(extra, as_standard(standard, baseline_of(standard, same)))
        result.messages.append(
            f"{source.name}: another copy of known comments, {len(update.changed)} decisions "
            f"or observations different"
        )
        return
    baseline = _choose(standard, group)
    group.baseline_id = baseline.id if baseline else None
    find_places(group, as_standard(standard, baseline))
    add_round(standard, group)
    exact = sum(comment.place_is_certain for comment in group.comments)
    unclear = sum(c.decision is Decision.TO_CHECK for c in group.comments)
    result.messages.append(
        f"{source.name}: {len(group.comments)} comments on "
        f"“{baseline.title if baseline else standard.version}”, {exact} placed exactly, "
        f"{unclear} decisions to check"
    )
