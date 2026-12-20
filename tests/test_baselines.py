import pytest

from normia.core import comments, outline
from normia.core.baselines import (
    add_earlier_draft,
    as_standard,
    differences,
    separate,
    versions,
)
from normia.core.comments import View
from normia.core.importing.comments import find_places
from normia.core.models import Article, Comment, CommentRound, Decision, Section, Standard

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
    update = comments.update_round(group, newer)
    assert (len(update.changed), len(update.added), update.is_older) == (1, 1, False)
    assert (group.title, len(group.comments)) == ("C", 4)

    older = comments.update_round(group, copy_of_table("A", "2021-01", [yes, later, yes]))
    assert older.is_older
    changed = group.comments[1]
    assert changed.decision is Decision.REFUSED
    assert [(h.source, h.decision) for h in changed.history] == [
        ("A", Decision.OPEN),
        ("B", Decision.ACCEPTED),
    ]
    again = comments.update_round(group, copy_of_table("C", "2021-05", [yes, no, yes, yes]))
    assert again.changed == again.added == []


def test_another_table_is_not_a_copy(current):
    current.comment_rounds.append(copy_of_table("A", "", [("(1)", Decision.ACCEPTED)]))
    other = CommentRound(comments=[Comment(label="XA-0", text="Something else")])
    assert comments.find_same_round(current, other) is None
