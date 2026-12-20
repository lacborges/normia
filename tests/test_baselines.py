import pytest
from docx import Document

from normia.core import comments, outline
from normia.core.baselines import (
    ChangeKind,
    add_earlier_draft,
    add_newer_version,
    as_standard,
    changes,
    differences,
    history,
    save_version,
    separate,
    versions,
)
from normia.core.comments import View
from normia.core.importing.comments import find_places
from normia.core.models import Article, Comment, CommentRound, Decision, Section, Standard
from normia.core.reports import write_version_changes

SNOW = "Roofs of garden sheds shall carry the snow load of the place where they are built."
SLOPE = "The slope of a tiled roof should be at least five degrees to let the water run off."
PAINT = "Wooden walls may be painted in any colour that the neighbours can bear to look at."


def text_of(quoted_texts):
    """{"2.1(1)": text} becomes sections with articles."""
    sections: dict[str, Section] = {}
    for quoted, text in quoted_texts.items():
        number, _, article = quoted.partition("(")
        section = sections.setdefault(number, Section(number=number, title="Roofs"))
        section.articles.append(Article(number=article.rstrip(")"), body=text))
    return Standard(sections=list(sections.values()))


def nodes(standard):
    return {outline.reference(e): e.node for e in outline.walk(standard)}


@pytest.fixture
def current():
    return text_of({"4.2(1)": SNOW, "4.2(2)": SLOPE.replace("five", "ten")})


@pytest.fixture
def compared(current):
    draft = text_of({"4.1(1)": SLOPE, "4.1(2)": PAINT, "4.1(3)": SNOW})
    return add_earlier_draft(current, draft, "First draft", "2020-11-08")


def test_paragraphs_are_recognised_after_renumbering(current, compared):
    now, then = nodes(current), nodes(as_standard(current, current.baselines[0]))
    assert then["4.1(1)"].id == now["4.2(2)"].id
    assert then["4.1(3)"].id == now["4.2(1)"].id
    assert then["4.1"].id == now["4.2"].id
    assert compared.without_match == ["4.1(2)"]
    assert all(match.is_certain for match in compared.matches)


def test_a_text_that_was_away_is_still_followed(current, compared):
    middle = text_of({"4.2(1)": SLOPE})
    add_earlier_draft(current, middle, "Second draft", "2021-03-01")
    oldest = text_of({"4.0(1)": SNOW, "4.0(2)": PAINT})
    add_earlier_draft(current, oldest, "Notes", "2019-01-01")
    assert [b.title for b in current.baselines] == ["Notes", "First draft", "Second draft"]
    snow = nodes(current)["4.2(1)"]
    assert [v.quoted for v in versions(current, snow.id)] == ["4.2(1)", "4.1(3)", "4.0(1)"]
    paint = nodes(as_standard(current, current.baselines[1]))["4.1(2)"]
    assert [v.quoted for v in versions(current, paint.id)] == ["4.1(2)", "4.0(2)"]
    Standard.model_validate(current.model_dump())  # no id is used twice


def test_unrelated_short_texts_are_not_matched(current):
    other = text_of({"9.9(1)": "Doors open to the outside."})
    assert add_earlier_draft(current, other, "Other", "2020").matches == []


def test_a_wrong_match_can_be_separated(current, compared):
    slope = nodes(current)["4.2(2)"].id
    baseline = current.baselines[0]
    comment = Comment(targets=[slope])
    current.comment_rounds.append(CommentRound(baseline_id=baseline.id, comments=[comment]))
    separate(current, slope, baseline.id)
    assert len(versions(current, slope)) == 1
    assert comment.targets == [nodes(as_standard(current, baseline))["4.1(1)"].id]
    assert comments.comments_in(current, current.id, View.TEXT_GONE) == [comment]


def test_differences_show_words():
    assert differences("at least five degrees", "at least ten degrees") == [
        ("same", "at least "),
        ("removed", "five"),
        ("added", "ten"),
        ("same", " degrees"),
    ]


def test_the_draft_is_suggested_from_the_quotes(current, compared):
    group = CommentRound(
        comments=[Comment(text="“at least five degrees” is wrong"), Comment(text="Nice")]
    )
    baseline, count = comments.suggest_draft(current, group)[0]
    assert (baseline.title, count) == ("First draft", 1)
    assert comments.suggest_draft(current, CommentRound())[0][0] is None


def test_comments_on_an_earlier_draft_follow_the_paragraph(current, compared):
    baseline = current.baselines[0]
    group = CommentRound(
        baseline_id=baseline.id,
        comments=[Comment(clause="4.1", paragraph=f"({n})") for n in (1, 2)],
    )
    assert find_places(group, as_standard(current, baseline)) == 0
    current.comment_rounds.append(group)
    slope = nodes(current)["4.2(2)"].id
    assert comments.comments_in(current, slope) == [group.comments[0]]
    assert comments.comments_in(current, current.id, View.TEXT_GONE) == [group.comments[1]]
    comments.release_lost_places(current)
    assert group.comments[1].targets


def test_clause_numbers_counted_from_one():
    draft = text_of({"4.0(1)": SNOW, "4.1(1)": SLOPE, "4.1(2)": PAINT})
    written = [("4.1", "(1)"), ("4.2", "(1)"), ("4.2", "(2)")]
    group = CommentRound(comments=[Comment(clause=c, paragraph=p) for c, p in written])
    assert find_places(group, draft) == 1
    found = nodes(draft)
    wanted = [found["4.0(1)"].id, found["4.1(1)"].id, found["4.1(2)"].id]
    assert [c.targets[0] for c in group.comments] == wanted
    assert all(c.place_is_certain for c in group.comments)


# --- copies of a table -------------------------------------------------------------------


def copy_of_table(title, saved, observations):
    return CommentRound(
        title=title,
        saved=saved,
        comments=[
            Comment(
                label=f"XA-{i}",
                text=f"Remark number {i}",
                observations=text,
                decision=decision,
            )
            for i, (text, decision) in enumerate(observations)
        ],
    )


def test_copies_of_a_table_keep_the_history(current):
    yes, no, later = (
        ("(1)", Decision.ACCEPTED),
        ("(3)", Decision.REFUSED),
        ("(4)", Decision.OPEN),
    )
    group = copy_of_table("B", "2021-03", [yes, yes, yes])
    current.comment_rounds.append(group)

    newer = copy_of_table("C", "2021-05", [yes, no, yes, yes])
    assert comments.find_same_round(current, newer) is group
    update = comments.update_round(current, group, newer)
    assert (len(update.changed), len(update.added), update.is_older) == (1, 1, False)
    assert (group.title, len(group.comments)) == ("C", 4)

    older = comments.update_round(current, group, copy_of_table("A", "2021-01", [yes, later, yes]))
    assert older.is_older
    changed = group.comments[1]
    assert changed.decision is Decision.REFUSED
    assert [(h.source, h.decision) for h in changed.history] == [
        ("A", Decision.OPEN),
        ("B", Decision.ACCEPTED),
    ]
    again = comments.update_round(
        current, group, copy_of_table("C", "2021-05", [yes, no, yes, yes])
    )
    assert again.changed == again.added == []


def test_another_table_is_not_a_copy(current):
    current.comment_rounds.append(copy_of_table("A", "", [("(1)", Decision.ACCEPTED)]))
    other = CommentRound(comments=[Comment(label="XA-0", text="Something else")])
    assert comments.find_same_round(current, other) is None


# --- versions ----------------------------------------------------------------------------


def summary(standard, version, before):
    return [(c.kind, c.place) for c in changes(standard, version, before)]


def test_a_newer_version_keeps_the_old_one(current):
    slope = nodes(current)["4.2(2)"]
    slope.rationale, slope.tags, slope.national_choice = "Rain.", ["roof", "import-check"], True
    snow_id = nodes(current)["4.2(1)"].id
    current.version, current.version_date, current.version_note = "Draft 1", "2026-01", "First"
    current.comment_rounds = [CommentRound(comments=[Comment(targets=[slope.id])])]

    newer = text_of({"5.1(1)": SLOPE.replace("five", "twelve"), "5.1(2)": PAINT})
    found = add_newer_version(current, newer, "Draft 2", "2026-02", "Draft 1")
    assert found.without_match == ["5.1(2)"]
    (before,) = current.baselines
    assert (before.title, before.date, before.note) == ("Draft 1", "2026-01", "First")
    assert (current.version, current.version_date) == ("Draft 2", "2026-02")
    now = nodes(current)["5.1(1)"]
    assert now.id == slope.id
    assert (now.rationale, now.tags, now.national_choice) == ("Rain.", ["roof"], True)
    assert current.comment_rounds[0].baseline_id == before.id
    assert summary(current, None, before) == [
        (ChangeKind.RENUMBERED, "5.1 (was 4.2)"),
        (ChangeKind.REMOVED, "4.2(1)"),
        (ChangeKind.CHANGED, "5.1(1) (was 4.2(2))"),
        (ChangeKind.NEW, "5.1(2)"),
    ]
    assert comments.comments_in(current, current.id, View.TEXT_GONE) == []

    # A paragraph that comes back is recognised.
    add_newer_version(current, text_of({"5.1(1)": SNOW}), "Draft 3", "2026-03", "Draft 2")
    assert nodes(current)["5.1(1)"].id == snow_id
    assert [b.title for b in current.baselines] == ["Draft 1", "Draft 2"]
    Standard.model_validate(current.model_dump())


def test_save_a_version_and_go_on(current):
    before = save_version(current, "Meeting", "After the meeting", "2026-12-20")
    article = nodes(current)["4.2(1)"]
    assert changes(current, None, before) == []
    article.body = "Something else."
    assert summary(current, None, before) == [(ChangeKind.CHANGED, "4.2(1)")]
    assert nodes(as_standard(current, before))["4.2(1)"].body == SNOW
    assert (before.note, current.version) == ("After the meeting", "")
    assert [(v, b) for v, b in history(current)] == [(None, before)]


def test_report_of_a_version(current, tmp_path):
    current.version = "Draft 1"
    target = nodes(current)["4.2(2)"].id
    remark = Comment(label="XA-7", decision=Decision.ACCEPTED, targets=[target])
    current.comment_rounds = [CommentRound(comments=[remark])]
    newer = text_of({"4.2(1)": SNOW, "4.2(2)": SLOPE})
    add_newer_version(current, newer, "Draft 2", "", "Draft 1")
    path = tmp_path / "changes.docx"
    count = write_version_changes(current, None, current.baselines[0], path, "2026-12-20")
    assert count == 1
    cells = [c.text for c in Document(str(path)).tables[0].rows[1].cells]
    assert cells[0] == "4.2(2)\nchanged"
    assert "ten degrees" in cells[1] and "five degrees" in cells[2]
    assert "XA-7: accepted" in cells[3]
