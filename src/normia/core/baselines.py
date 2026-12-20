"""Earlier drafts of a standard: recognise their paragraphs and compare their texts."""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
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
    """An article of the earlier draft recognised in a later text."""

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
    without_match: list[str]  # references in the earlier draft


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


def add_earlier_draft(standard: Standard, draft: Standard, title: str, date: str) -> Comparison:
    """Keep the draft as a baseline, and give its paragraphs the ids they have later.

    The draft is compared with the next later text first, because that one is the most alike,
    then with the others, for paragraphs that were away for a while.
    """
    baseline = Baseline(title=title, date=date, sections=draft.sections)
    later = [b for b in standard.baselines if b.date > date]
    earlier = [b for b in standard.baselines if b.date <= date]
    texts = [as_standard(standard, b) for b in [*later, None, *reversed(earlier)]]

    articles: dict[UUID, UUID] = {}
    sections: dict[UUID, UUID] = {}
    matches: list[Match] = []
    for text in texts:
        taken = set(articles.values())
        old = [c for c in _articles(draft) if c.entry.node.id not in articles]
        new = [c for c in _articles(text) if c.entry.node.id not in taken]
        for first, second, similarity in _match_articles(old, new):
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
    standard.pictures = {**draft.pictures, **standard.pictures}
    standard.baselines = sorted([*standard.baselines, baseline], key=lambda b: b.date)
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
                title = baseline.title if baseline else "Current text"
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
