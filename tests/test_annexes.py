import pytest
from docx import Document

from normia.core import outline, storage
from normia.core.annexes import (
    OtherStandard,
    accept_returned,
    add_annex,
    choice_of,
    compare_returned,
    confirm,
    copy_for_country,
    find_open_points,
    open_points,
    rows,
    set_choice,
)
from normia.core.baselines import add_earlier_draft
from normia.core.models import (
    Article,
    Choice,
    Comment,
    CommentRound,
    Observation,
    Section,
    Standard,
)
from normia.core.reports import write_annex, write_overview


def entries(standard):
    return {outline.reference(e): e for e in outline.walk(standard)}


@pytest.fixture
def open_standard(standard):
    """With two places left to the countries: 2.1(2) and annex A."""
    entries(standard)["2.1(2)"].node.notes = "NOTE The National Annex can give another value."
    application = "National choice on the application of this informative annex is given elsewhere."
    standard.sections += [
        Section(
            number="0.5",
            title="Introduction",
            articles=[Article(number="1", body="About the National Annex.")],
        ),
        Section(
            number="A",
            title="Annex A (informative) Anchors",
            sections=[Section(number="A.1", articles=[Article(number="1", body=application)])],
        ),
    ]
    return standard


@pytest.fixture
def swiss(open_standard):
    return add_annex(open_standard, "CH")


def test_open_places_are_found(open_standard):
    assert find_open_points(open_standard) == 2
    assert [outline.reference(e) for e in open_points(open_standard)] == ["2.1(2)", "A"]
    assert find_open_points(open_standard) == 0


def test_a_new_annex_lists_what_is_open(open_standard, swiss):
    found = rows(open_standard, open_standard.id)
    assert [(r.annex.country, r.place, r.status) for r in found] == [
        ("CH", "2.1(2)", Choice.UNDECIDED),
        ("CH", "A", Choice.UNDECIDED),
    ]
    assert swiss.code == "XX 1000-1/NA"


def test_countries_side_by_side(open_standard, swiss):
    add_annex(open_standard, "AT")
    slope = entries(open_standard)["2.1(2)"]
    set_choice(swiss, slope, Choice.NATIONAL, "Use $8°$.", "Snow.")
    found = rows(open_standard, slope.node.id)
    assert [(r.annex.country, r.status) for r in found] == [
        ("AT", Choice.UNDECIDED),
        ("CH", Choice.NATIONAL),
    ]
    assert len(rows(open_standard, open_standard.id, swiss)) == 2


def test_a_change_of_the_standard_must_be_checked(open_standard, swiss):
    slope = entries(open_standard)["2.1(2)"]
    choice = set_choice(swiss, slope, Choice.RECOMMENDED, "", "")
    anchors = entries(open_standard)["A"]
    applied = set_choice(swiss, anchors, Choice.NORMATIVE, "", "")
    assert not any(r.must_be_checked for r in rows(open_standard, open_standard.id))

    slope.node.number = "7"  # renumbering does not matter
    assert not any(r.must_be_checked for r in rows(open_standard, open_standard.id))
    slope.node.body = "The slope should exceed $6°$."
    anchors.node.sections[0].articles[0].body += " More."
    assert all(r.must_be_checked for r in rows(open_standard, open_standard.id))
    set_choice(swiss, slope, Choice.RECOMMENDED, "Other words.", "")
    assert rows(open_standard, slope.node.id)[0].must_be_checked
    confirm(choice, slope)
    confirm(applied, anchors)
    assert not any(r.must_be_checked for r in rows(open_standard, open_standard.id))


def test_choices_survive_the_deletion_of_their_article(open_standard, swiss):
    slope = entries(open_standard)["2.1(2)"]
    set_choice(swiss, slope, Choice.NATIONAL, "Use 8.", "")
    outline.remove(slope)
    gone = [r for r in rows(open_standard, open_standard.id) if r.entry is None]
    assert [r.place for r in gone] == ["gone, was 2.1(2)"]
    assert gone[0].must_be_checked


def test_only_one_country_is_sent(open_standard, swiss):
    add_annex(open_standard, "AT")
    article = entries(open_standard)["2.1(2)"].node
    article.rationale, article.tags = "Internal.", ["secret"]
    open_standard.version_note = "Quarrel"
    open_standard.comment_rounds = [CommentRound(comments=[Comment(text="Confidential")])]
    open_standard.observations = [Observation(text="Private")]
    add_earlier_draft(open_standard, Standard(sections=[Section(title="Old")]), "Old", "2020")
    text = storage.dumps(copy_for_country(open_standard, swiss))
    for hidden in ("Internal.", "secret", "Confidential", "Private", "Quarrel", '"Old"', '"AT"'):
        assert hidden not in text
    assert '"CH"' in text
    assert article.rationale == "Internal."  # the original is untouched


def test_an_annex_comes_back(open_standard, swiss):
    sent = storage.loads(storage.dumps(copy_for_country(open_standard, swiss))).standard
    assert compare_returned(open_standard, sent)[0].differences == []
    theirs = sent.national_annexes[0]
    slope = entries(sent)["2.1(2)"]
    set_choice(theirs, slope, Choice.NATIONAL, "Use 8.", "")
    theirs.edition = "2027"
    (returned,) = compare_returned(open_standard, sent)
    assert returned.differences == ["Edition", "2.1(2): not decided → national choice"]
    assert choice_of(swiss, slope.node.id) is None
    accept_returned(open_standard, sent, returned)
    (annex,) = open_standard.national_annexes
    assert choice_of(annex, slope.node.id).text == "Use 8."
    with pytest.raises(OtherStandard):
        compare_returned(open_standard, Standard())


def test_word_reports(open_standard, swiss, tmp_path):
    found = entries(open_standard)
    set_choice(swiss, found["2.1(2)"], Choice.NATIONAL, "Use $8°$.", "Not for print.")
    set_choice(swiss, found["1(1)"], Choice.INFORMATION, "See the sheds guide.", "")
    path = tmp_path / "annex.docx"
    assert write_annex(open_standard, swiss, path, "2026-12-20") == 3
    document = Document(str(path))
    titles = [p.text for p in document.paragraphs if p.style.name == "Heading 1"]
    assert titles == [
        "1  National choices",
        "2  Application of the annexes",
        "3  Additional information",
    ]
    assert [c.text for c in document.tables[0].rows[1].cells] == [
        "2.1(2)",
        "National choice",
        "Use 8°.",
    ]
    assert "Not for print." not in document.element.xml

    add_annex(open_standard, "AT")
    assert write_overview(open_standard, path, "2026-12-20") == 3
    table = Document(str(path)).tables[0]
    assert [c.text for c in table.rows[0].cells] == ["Clause", "AT", "CH"]
    assert table.rows[2].cells[2].text == "national choice\nUse 8°."
