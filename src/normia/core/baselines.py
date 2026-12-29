"""Earlier drafts of a standard: recognise their paragraphs and compare their texts."""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID, uuid4

from normia.core.markup import plain_text
from normia.core.models import Article, Baseline, CommentRound, Node, Section, Standard
from normia.core.outline import Entry, reference, walk
from normia.core.pictures import without_pictures

SAME_TEXT = 0.75  # above this similarity, two paragraphs are the same without doubt
ALIKE = 0.5  # enough for a match that the user should confirm
ALIKE_SAME_NUMBER = 0.3  # enough if the number is the same too
ALIKE_ELSEWHERE = 0.6  # needed between sections with different titles


@dataclass(frozen=True)
class Match:
    """An article of the added draft ("old") recognised in another text ("new")."""

    old: str
    new: str
    node_id: UUID
    similarity: float

    @property
    def is_certain(self) -> bool:
        return self.similarity >= SAME_TEXT


@dataclass
class Comparison:
    """Result of adding an earlier draft."""

    baseline: Baseline
    matches: list[Match]
    without_match: list[str]  # references in the added draft


def as_standard(standard: Standard, baseline: Baseline | None) -> Standard:
    """The earlier draft in the form of a Standard, to navigate and search it."""
    if baseline is None:
        return standard
    return Standard(
        id=standard.id,
        code=standard.code,
        title=baseline.title,
        language=standard.language,
        sections=baseline.sections,
        pictures=standard.pictures,
    )


def baseline_of(standard: Standard, group: CommentRound) -> Baseline | None:
    return next((b for b in standard.baselines if b.id == group.baseline_id), None)


# --- recognising paragraphs --------------------------------------------------------------


def _words(text: str) -> Counter[str]:
    return Counter(re.findall(r"\w+", plain_text(without_pictures(text)).casefold())[:500])


def _similarity(first: Counter[str], second: Counter[str]) -> float:
    total = first.total() + second.total()
    return 2 * (first & second).total() / total if total else 0.0


def _full_text(article: Article) -> str:
    return "\n\n".join(part for part in (article.title, article.body, article.notes) if part)


@dataclass
class _Candidate:
    entry: Entry
    words: Counter[str]
    quoted: str


def _articles(standard: Standard) -> list[_Candidate]:
    return [
        _Candidate(entry, _words(_full_text(entry.node)), reference(entry))
        for entry in walk(standard)
        if isinstance(entry.node, Article)
    ]


def _match_articles(old: list[_Candidate], new: list[_Candidate]) -> list[tuple]:
    """Pairs (old, new, similarity), the most similar first, each article used once."""
    scores = []
    for i, first in enumerate(old):
        for j, second in enumerate(new):
            similarity = _similarity(first.words, second.words)
            same_number = first.quoted == second.quoted
            needed = ALIKE_SAME_NUMBER if same_number else ALIKE
            if needed <= similarity < ALIKE_ELSEWHERE:
                titles = [_words(c.entry.parent.title) for c in (first, second)]
                if _similarity(*titles) < 0.4:
                    continue
            if similarity >= needed:
                # The small bonus decides between paragraphs with nearly the same text.
                scores.append((similarity + 0.05 * same_number, similarity, i, j))
    scores.sort(key=lambda score: (-score[0], score[2], score[3]))
    used_old, used_new, pairs = set(), set(), []
    for _, similarity, i, j in scores:
        if i not in used_old and j not in used_new:
            used_old.add(i)
            used_new.add(j)
            pairs.append((old[i], new[j], similarity))
    return pairs


def _match_sections(old: Standard, new: Standard, articles: dict[UUID, UUID]) -> dict[UUID, UUID]:
    """Sections are the same if their titles are alike and they share their paragraphs."""

    def inside(standard: Standard) -> dict[UUID, set[UUID]]:
        above = {e.node.id: e.parent.id if e.parent else None for e in walk(standard)}
        content: dict[UUID, set[UUID]] = defaultdict(set)
        for entry in walk(standard):
            if isinstance(entry.node, Article):
                node_id = entry.parent.id
                while node_id is not None:
                    content[node_id].add(entry.node.id)
                    node_id = above[node_id]
        return content

    old_content, new_content = inside(old), inside(new)
    new_sections = [e.node for e in walk(new) if isinstance(e.node, Section)]
    scores = []
    for entry in walk(old):
        section = entry.node
        if not isinstance(section, Section):
            continue
        moved = {articles[a] for a in old_content[section.id] if a in articles}
        for other in new_sections:
            size = len(old_content[section.id]) + len(new_content[other.id])
            shared = 2 * len(moved & new_content[other.id]) / size if size else 0.0
            title = _similarity(_words(section.title), _words(other.title))
            same_number = bool(section.number) and section.number == other.number
            score = shared + title + 0.1 * same_number
            if score >= 0.8:
                scores.append((score, section.id, other.id))
    scores.sort(key=lambda score: -score[0])
    result: dict[UUID, UUID] = {}
    for _, first, second in scores:
        if first not in result and second not in result.values():
            result[first] = second
    return result


def _recognise(draft: Standard, texts: list[Standard]) -> tuple[list[Match], list[str]]:
    """Give the draft the ids of the texts, which are compared one after the other.

    The text that is the most alike comes first. The others are for paragraphs that were away
    for a while. Returns the matches and the articles that are in none of the texts.
    """
    articles: dict[UUID, UUID] = {}
    sections: dict[UUID, UUID] = {}
    matches: list[Match] = []
    for text in texts:
        taken = set(articles.values())
        own = [c for c in _articles(draft) if c.entry.node.id not in articles]
        other = [c for c in _articles(text) if c.entry.node.id not in taken]
        for first, second, similarity in _match_articles(own, other):
            node_id = second.entry.node.id
            articles[first.entry.node.id] = node_id
            matches.append(Match(first.quoted, second.quoted, node_id, similarity))
        for first, second in _match_sections(draft, text, articles).items():
            if first not in sections and second not in sections.values():
                sections[first] = second
    without = [c.quoted for c in _articles(draft) if c.entry.node.id not in articles]
    new_ids = articles | sections
    for entry in list(walk(draft)):
        if entry.node.id in new_ids:
            entry.node.id = new_ids[entry.node.id]
    return matches, without


def add_earlier_draft(standard: Standard, draft: Standard, title: str, date: str) -> Comparison:
    """Keep the draft as an earlier version, at its place in time."""
    baselines = standard.baselines
    position = next((i for i, b in enumerate(baselines) if b.date > date), len(baselines))
    order = [*baselines[position:], None, *reversed(baselines[:position])]
    matches, without = _recognise(draft, [as_standard(standard, b) for b in order])
    baseline = Baseline(title=title, date=date, source=draft.source, sections=draft.sections)
    standard.pictures = {**draft.pictures, **standard.pictures}
    standard.baselines = [*baselines[:position], baseline, *baselines[position:]]
    return Comparison(baseline, matches, without)


def _keep_current(standard: Standard, title: str, sections: list[Section]) -> Baseline:
    baseline = Baseline(
        title=title,
        date=standard.version_date,
        note=standard.version_note,
        source=standard.source.model_copy(deep=True) if standard.source else None,
        sections=sections,
    )
    standard.baselines = [*standard.baselines, baseline]
    for group in standard.comment_rounds:
        if group.baseline_id is None:
            group.baseline_id = baseline.id
    for cause in standard.causes:
        if cause.version_id is None:
            cause.version_id = baseline.id
    return baseline


def save_version(standard: Standard, title: str, note: str, date: str) -> Baseline:
    """Keep the present text as a version and go on working, like a commit."""
    standard.version_date, standard.version_note = date, note
    copies = [section.model_copy(deep=True) for section in standard.sections]
    baseline = _keep_current(standard, title, copies)
    standard.version = standard.version_date = standard.version_note = ""
    return baseline


def add_newer_version(
    standard: Standard, draft: Standard, title: str, date: str, previous_title: str
) -> Comparison:
    """The draft becomes the current text. The present one is kept as an earlier version.

    Rationale, tags and marks for national choices go along with their article. Comments stay
    with the version they were written for.
    """
    order = [None, *reversed(standard.baselines)]
    matches, without = _recognise(draft, [as_standard(standard, b) for b in order])
    before = {entry.node.id: entry.node for entry in walk(standard)}
    for entry in walk(draft):
        node, old = entry.node, before.get(entry.node.id)
        if isinstance(node, Article) and isinstance(old, Article):
            node.rationale = old.rationale
            node.tags = [*(tag for tag in old.tags if tag != "import-check"), *node.tags]
        if isinstance(node, Article | Section) and isinstance(old, Article | Section):
            node.national_choice = node.national_choice or old.national_choice
    baseline = _keep_current(standard, previous_title, standard.sections)
    standard.sections = draft.sections
    standard.source = draft.source
    standard.pictures = {**draft.pictures, **standard.pictures}
    standard.title = draft.title or standard.title
    standard.version, standard.version_date, standard.version_note = title, date, ""
    return Comparison(baseline, matches, without)


def separate(standard: Standard, node_id: UUID, baseline_id: UUID) -> None:
    """The user says that the paragraph of this draft, and so of older ones, is another one."""
    position = next(i for i, b in enumerate(standard.baselines) if b.id == baseline_id)
    new_id = uuid4()
    for baseline in standard.baselines[: position + 1]:
        for entry in list(walk(as_standard(standard, baseline))):
            if entry.node.id == node_id:
                entry.node.id = new_id
        for group in standard.comment_rounds:
            if group.baseline_id == baseline.id:
                for comment in group.comments:
                    comment.targets = [new_id if t == node_id else t for t in comment.targets]


# --- comparing texts ---------------------------------------------------------------------


@dataclass(frozen=True)
class Version:
    """One paragraph as it was in one draft."""

    title: str
    quoted: str
    text: str
    baseline_id: UUID | None = None


def node_text(node: Node) -> str:
    return _full_text(node) if isinstance(node, Article) else node.title


def versions(standard: Standard, node_id: UUID) -> list[Version]:
    """The texts of a paragraph or the titles of a section, the current one first."""
    result = []
    for baseline in [None, *reversed(standard.baselines)]:
        for entry in walk(as_standard(standard, baseline)):
            if entry.node.id == node_id:
                title = baseline.title if baseline else standard.version or "Current text"
                baseline_id = baseline.id if baseline else None
                text = node_text(entry.node)
                result.append(Version(title, reference(entry), text, baseline_id))
                break
    return result


# Formulas and pictures stay in one piece, or they could not be shown any more.
_TOKENS = re.compile(r"\$\$[^$\n]+\$\$|\$[^$\n]+\$|!\[[^\]]*\]\([^)]*\)|\s+|[^\s$!]+|[$!]")


def differences(old: str, new: str) -> list[tuple[str, str]]:
    """Pieces of text with "same", "removed" or "added", word by word."""
    first, second = _TOKENS.findall(old), _TOKENS.findall(new)
    result: list[tuple[str, str]] = []
    matcher = difflib.SequenceMatcher(None, first, second, autojunk=len(first) > 2000)
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal":
            result.append(("same", "".join(first[a:b])))
            continue
        if b > a:
            result.append(("removed", "".join(first[a:b])))
        if d > c:
            result.append(("added", "".join(second[c:d])))
    return result


# --- changes from one version to the next ------------------------------------------------


class ChangeKind(StrEnum):
    NEW = "new"
    CHANGED = "changed"
    RENUMBERED = "renumbered"
    REMOVED = "removed"


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    node_id: UUID
    old_reference: str
    new_reference: str
    old_text: str
    new_text: str

    @property
    def place(self) -> str:
        if self.kind is ChangeKind.REMOVED:
            return self.old_reference
        if self.old_reference and self.old_reference != self.new_reference:
            return f"{self.new_reference} (was {self.old_reference})"
        return self.new_reference


def history(standard: Standard) -> list[tuple[Baseline | None, Baseline | None]]:
    """Each version with the one before it, the current text (None) first."""
    newest_first = [None, *reversed(standard.baselines)]
    return list(zip(newest_first, newest_first[1:], strict=False))


def changes(standard: Standard, version: Baseline | None, before: Baseline) -> list[Change]:
    """What a version changed, in reading order. Removed parts come where they were."""
    old = {e.node.id: e for e in walk(as_standard(standard, before)) if e.parent}
    new = {e.node.id: e for e in walk(as_standard(standard, version)) if e.parent}

    def compare(node_id: UUID) -> Change | None:
        first, second = old.get(node_id), new.get(node_id)
        texts = [node_text(e.node) if e else "" for e in (first, second)]
        quoted = [reference(e) if e else "" for e in (first, second)]
        if first is None:
            kind = ChangeKind.NEW
        elif second is None:
            kind = ChangeKind.REMOVED
        elif texts[0].split() != texts[1].split():
            kind = ChangeKind.CHANGED
        elif quoted[0] != quoted[1] and first.node.number != second.node.number:
            kind = ChangeKind.RENUMBERED
        else:
            return None
        return Change(kind, node_id, *quoted, *texts)

    result = []
    order = list(old)
    removed_after: dict[UUID | None, list[UUID]] = defaultdict(list)
    last = None
    for node_id in order:
        if node_id in new:
            last = node_id
        else:
            removed_after[last].append(node_id)
    for node_id in [None, *new]:
        own = [node_id] if node_id else []
        result += [compare(i) for i in [*own, *removed_after.get(node_id, [])]]
    return [change for change in result if change]
