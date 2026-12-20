import pytest
from docx import Document
from lxml import etree
from test_markup import png

from normia.core import outline, storage
from normia.core.comments import release_lost_places
from normia.core.formulas import FormulaError
from normia.core.importing.pictures import convert_picture
from normia.core.models import (
    Comment,
    CommentRound,
    Decision,
    Kind,
    Observation,
    Purpose,
    State,
)
from normia.core.observations import (
    count_active,
    from_comment,
    is_outdated,
    new_observation,
    observation_of,
    observations_in,
    propose,
    target_article,
)
from normia.core.pictures import add_picture, picture_link
from normia.core.reports import OMITTED, changed_passages, write_changes, write_list
from normia.core.word_math import word_formula


def nodes(standard):
    return {outline.reference(e): e.node for e in outline.walk(standard)}


def test_observations_belong_to_their_clause(standard):
    found = nodes(standard)
    first = new_observation(standard, found["2.1(1)"].id, "2026-12-20")
    first.author = "Ana"
    second = new_observation(standard, standard.id, "2026-12-21")
    assert second.author == "Ana"
    assert second.targets == []
    assert observations_in(standard, found["2"].id) == [first]
    assert observations_in(standard, standard.id) == [first, second]
    second.state = State.SETTLED
    assert observations_in(standard, standard.id, active_only=True) == [first]
    counts = count_active(standard)
    assert (counts[standard.id], counts[found["2"].id], counts[found["1"].id]) == (1, 1, 0)


def test_a_refused_comment_is_kept_for_the_next_generation(standard):
    article = nodes(standard)["2.1(2)"]
    comment = Comment(
        label="XA-1",
        member="XA",
        text="Too flat.",
        proposal="Use 10.",
        observations="(3) No time.",
        decision=Decision.REFUSED,
        targets=[article.id],
    )
    group = CommentRound(title="Enquiry", date="2026-01-01", comments=[comment])
    made = from_comment(standard, comment, group)
    assert (made.kind, made.purpose) == (Kind.NEED, Purpose.THIRD_GENERATION)
    assert made.source == "Comment XA-1, Enquiry"
    assert made.targets == [article.id]
    for part in ("Too flat.", "Use 10.", "(3) No time."):
        assert part in made.text
    assert observation_of(standard, comment) is made


def test_proposals(standard):
    article = nodes(standard)["2.1(2)"]
    observation = new_observation(standard, article.id, "")
    assert target_article(standard, observation) is article
    propose(observation, article, "New text.", "")
    assert observation.proposal.old_body == article.body
    assert not is_outdated(observation, article)
    article.body = "Changed by someone."
    assert is_outdated(observation, article)
    propose(observation, article, article.body, article.notes)
    assert observation.proposal is None


def test_deleted_text_does_not_delete_observations(standard):
    entry = next(e for e in outline.walk(standard) if outline.reference(e) == "2.1(2)")
    observation = new_observation(standard, entry.node.id, "")
    outline.remove(entry)
    release_lost_places(standard)
    assert observation.targets == []
    assert standard.observations == [observation]


def test_pictures_of_a_proposal_are_saved(standard):
    article = nodes(standard)["2.1(2)"]
    key = add_picture(standard.pictures, convert_picture(png())[0])
    observation = new_observation(standard, article.id, "")
    propose(observation, article, picture_link(key), "")
    assert key in storage.loads(storage.dumps(standard)).standard.pictures


# --- reports -----------------------------------------------------------------------------


def all_text(path):
    document = Document(str(path))
    cells = [c.text for t in document.tables for row in t.rows for c in row.cells]
    return [p.text for p in document.paragraphs], cells


def observe(standard, quoted, purpose, **values):
    node = nodes(standard)[quoted]
    observation = Observation(purpose=purpose, targets=[node.id], **values)
    standard.observations.append(observation)
    return observation, node


def test_corrigendum(standard, tmp_path):
    key = add_picture(standard.pictures, convert_picture(png())[0])
    late, article = observe(standard, "2.1(2)", Purpose.CORRIGENDUM, text="Rain.\n\nReports.")
    propose(late, article, rf"The slope shall exceed $\frac{{1}}{{2}}$. {picture_link(key)}", "")
    early, article = observe(standard, "1(1)", Purpose.CORRIGENDUM, text="Typo.")
    propose(early, article, "This document applies to garden sheds.", "NOTE New.")
    observe(standard, "2.1(1)", Purpose.CORRIGENDUM, text="No wording yet.")
    observe(standard, "2.1(1)", Purpose.AMENDMENT, text="Something else.")
    gone, _ = observe(standard, "2.1(1)", Purpose.CORRIGENDUM, text="Bad idea.")
    gone.state = State.REJECTED

    path = tmp_path / "report.docx"
    assert write_changes(standard, Purpose.CORRIGENDUM, path, "2026-12-20") == 2
    paragraphs, cells = all_text(path)
    assert cells[:4] == ["Place", "Old text", "New text", "Reason"]
    assert cells[4].startswith("1(1)")
    assert cells[5] == "This document applies to sheds."
    assert cells[6] == "This document applies to garden sheds.\nNOTE New."
    assert cells[8].startswith("2.1(2)")
    assert cells[11] == "Rain.\nReports."
    assert "No wording yet." in paragraphs
    assert not {"Something else.", "Bad idea."} & set(paragraphs)
    document = Document(str(path))
    row = document.tables[0].rows[2]
    assert [r.text for r in row.cells[1].paragraphs[0].runs if r.font.strike][0] == "should"
    assert "m:f>" in row.cells[2]._tc.xml
    assert "pic:pic" in row.cells[2]._tc.xml


def test_long_texts_show_only_what_changes():
    old = "\n\n".join([f"Paragraph {i} " + "word " * 30 for i in range(9)])
    new = old.replace("Paragraph 4", "Clause 4")
    before, after = changed_passages(old, new)
    assert len(before) == 3
    assert before[0] == before[2] == OMITTED
    assert after[1].startswith("Clause 4")


def test_list_for_the_next_generation(standard, tmp_path):
    purpose = Purpose.THIRD_GENERATION
    observe(standard, "2.1(1)", purpose, text="Add wind.", author="Ana", source="Meeting")
    standard.observations.append(Observation(purpose=purpose, text="Shorter document."))
    path = tmp_path / "list.docx"
    assert write_list(standard, purpose, path, "2026-12-20") == 2
    paragraphs, _ = all_text(path)
    wanted = ["Whole document", "Shorter document.", "2  Roofs", "Add wind.", "Source: Meeting"]
    assert [p for p in paragraphs if p in wanted] == wanted
    assert write_list(standard, None, path, "2026-12-20") == 2


# --- formulas for Word -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("latex", "parts"),
    [
        (r"\frac{a}{b_{c}}", ["m:f", "m:num", "m:den", "m:sSub"]),
        (r"\dot{ε}_{0}=10^{-4}", ["m:acc", "m:sSub", "m:sSup"]),
        (r"\sqrt{x}+\sqrt[3]{y}", ["m:rad", "m:degHide"]),
        (r"x_{a}^{2}", ["m:sSubSup"]),
    ],
)
def test_word_formulas(latex, parts):
    xml = etree.tostring(word_formula(latex)).decode()
    for part in parts:
        assert f"<{part}" in xml


def test_wrong_word_formula():
    with pytest.raises(FormulaError):
        word_formula(r"a_{b}_{c}")
