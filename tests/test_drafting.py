"""From a comment to the changed text, and the exports."""

import pytest
from docx import Document
from pypdf import PdfReader
from test_markup import png

from normia.core import outline
from normia.core.annexes import add_annex, set_choice
from normia.core.baselines import add_newer_version, save_version
from normia.core.comments import View, comments_in, without_effect
from normia.core.drafting import (
    apply_all,
    apply_proposal,
    can_apply,
    cause_of,
    effects,
    ready_to_apply,
    reasons,
    set_cause,
)
from normia.core.exports import ExportOptions, write_markdown, write_word
from normia.core.importing.draft import import_draft
from normia.core.importing.pictures import convert_picture
from normia.core.models import Choice, Comment, CommentRound, Decision, Purpose, State
from normia.core.observations import from_comment, is_outdated, new_observation, propose
from normia.core.pdf import write_pdf
from normia.core.pictures import add_picture, picture_link
from normia.core.reports import write_changes, write_version_changes


def entries(standard):
    return {outline.reference(e): e for e in outline.walk(standard)}


def test_from_a_comment_to_the_corrigendum(standard, tmp_path):
    article = entries(standard)["2.1(2)"].node
    old = article.body
    comment = Comment(
        label="XA-1", text="Too flat.", decision=Decision.ACCEPTED, targets=[article.id]
    )
    group = CommentRound(title="Enquiry", comments=[comment])
    standard.comment_rounds = [group]
    before = save_version(standard, "Draft 1", "", "2026-01-01")
    assert without_effect(standard) == [comment]

    observation = from_comment(standard, comment, group)
    observation.purpose = Purpose.CORRIGENDUM
    assert not can_apply(standard, observation)
    propose(observation, article, "The slope shall exceed $8°$.", "NOTE New.")
    assert can_apply(standard, observation)
    apply_proposal(standard, observation, "2026-02-01")
    assert (article.body, article.notes) == ("The slope shall exceed $8°$.", "NOTE New.")
    assert (observation.state, observation.applied) == (State.SETTLED, "2026-02-01")
    assert not can_apply(standard, observation)
    assert not is_outdated(observation, article)

    found = reasons(standard, article.id, None, before)
    assert (found.comments, found.observations) == ([comment], [observation])
    assert effects(standard, comment) == [("current text", article.id)]
    assert without_effect(standard) == []

    # The corrigendum still shows the old text.
    write_changes(standard, Purpose.CORRIGENDUM, tmp_path / "c.docx", "2026-02-01")
    cells = [c.text for c in Document(str(tmp_path / "c.docx")).tables[0].rows[1].cells]
    assert cells[1] == old.replace("$", "")
    assert cells[2].startswith("The slope shall exceed 8°.")

    # With the next version the reason goes along.
    after = save_version(standard, "Draft 2", "", "2026-03-01")
    assert cause_of(standard, article.id, None) is None
    assert cause_of(standard, article.id, after).comments == [comment.id]
    assert effects(standard, comment) == [("Draft 2", article.id)]
    path = tmp_path / "v.docx"
    assert write_version_changes(standard, after, before, path, "2026-03-01") == 1
    row = Document(str(path)).tables[0].rows[1]
    assert [r.text for p in row.cells[3].paragraphs for r in p.runs if r.bold] == ["XA-1: accepted"]


def test_two_proposals_for_one_article(standard):
    article = entries(standard)["2.1(2)"].node
    for text in ("First.", "Second."):
        observation = new_observation(standard, article.id, "")
        propose(observation, article, text, "")
        observation.state = State.SETTLED
    open_one = new_observation(standard, article.id, "")
    propose(open_one, article, "Third.", "")
    assert len(ready_to_apply(standard)) == 2
    assert apply_all(standard, "2026-01-01") == 1
    assert article.body == "First."
    assert is_outdated(standard.observations[1], article)
    apply_proposal(standard, standard.observations[1], "2026-01-02")  # the user insists
    assert article.body == "Second."
    assert len(cause_of(standard, article.id, None).observations) == 2


def test_accepted_comments_without_effect(standard):
    nodes = {k: e.node for k, e in entries(standard).items()}
    comments = {
        quoted: Comment(decision=Decision.ACCEPTED, targets=[nodes[quoted].id])
        for quoted in ("1(1)", "2.1(1)", "2.1")
    }
    comments["refused"] = Comment(decision=Decision.REFUSED, targets=[nodes["1(1)"].id])
    standard.comment_rounds = [CommentRound(comments=list(comments.values()))]
    newer = standard.model_copy(deep=True)
    changed = entries(newer)["2.1(1)"].node
    changed.body = "Roofs shall carry the snow and the wind."
    add_newer_version(standard, newer, "Draft 2", "", "Draft 1")
    # 2.1 contains the changed paragraph, so its comment had an effect.
    assert without_effect(standard) == [comments["1(1)"]]
    assert comments_in(standard, standard.id, View.NO_EFFECT) == [comments["1(1)"]]
    version = standard.baselines[0]
    set_cause(standard, nodes["1(1)"].id, None, [comments["1(1)"].id], [], "")
    assert without_effect(standard) == []
    set_cause(standard, nodes["1(1)"].id, None, [], [], " ")
    assert standard.causes == []
    assert reasons(standard, nodes["2.1(1)"].id, None, version).possible_comments


# --- exports -----------------------------------------------------------------------------


@pytest.fixture
def rich(standard):
    """Everything a text can contain."""
    key = add_picture(standard.pictures, convert_picture(png())[0])
    standard.version = "Draft 3"
    article = entries(standard)["2.1(2)"].node
    article.title = "Slope"
    article.body = (
        "With $\\dot{ε}$ and $T_{Ed}$ ≤ 5:\n\n- one\n- two $x^{2}$\n\n"
        f"$$s=\\frac{{a}}{{b}}$$ (2.1)\n\nTable 2.1: Slopes $α_{{min}}$\n\n"
        "| Roof || Slope |\n| --- | --- | --- |\n| Tiles | a | 20 |\n| ^^ | b | 25 |\n\n"
        f"{picture_link(key)}\n\nFigure 2.1: A shed"
    )
    article.notes = "NOTE 1 A dog house.\n\n- small\n- smaller"
    article.rationale = "Nobody knows."
    article.tags = ["secret"]
    return standard


def test_word_export_can_be_imported_again(rich, tmp_path):
    path = tmp_path / "export.docx"
    rich.code = "prEN 99999-1"  # the import looks for a European number
    assert write_word(rich, path, ExportOptions()) == 3
    again = import_draft(path).standard
    assert (again.title, list(entries(again))[1:]) == (rich.title, list(entries(rich))[1:])
    before, after = (entries(s)["2.1(2)"].node for s in (rich, again))
    assert after.body.startswith("**Slope** ") or after.body.startswith("Slope ")
    assert after.notes == before.notes
    for part in ("- one\n- two $x^{2}$", "(2.1)", "| Tiles | a | 20 |", "| ^^ | b | 25 |"):
        assert part in after.body
    assert "](picture:" in after.body
    text = "\n".join(p.text for p in Document(str(path)).paragraphs)
    assert "Nobody knows." not in text and "secret" not in text
    write_word(rich, path, ExportOptions(rationale=True))
    assert "Nobody knows." in "\n".join(p.text for p in Document(str(path)).paragraphs)


def test_export_with_a_national_annex(rich, tmp_path):
    found = entries(rich)
    found["2.1(1)"].node.national_choice = True
    annex = add_annex(rich, "CH")
    set_choice(annex, found["2.1(2)"], Choice.NATIONAL, "At least $8°$.", "Hidden reason.")
    options = ExportOptions(annex=annex)
    path = tmp_path / "ch.md"
    write_markdown(rich, path, options)
    text = path.read_text(encoding="utf-8")
    assert "> **CH: national choice**\n>\n> At least $8°$." in text
    assert "> **CH: not decided yet**" in text
    assert "Hidden reason." not in text
    write_word(rich, tmp_path / "ch.docx", options)
    styles = [
        p.text for p in Document(str(tmp_path / "ch.docx")).paragraphs if p.style.name == "National"
    ]
    assert styles == ["CH: not decided yet", "CH: national choice  At least 8°."]


def test_markdown_export(rich, tmp_path):
    path = tmp_path / "my text.md"
    assert write_markdown(rich, path, ExportOptions()) == 3
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# XX 1000-1 – Design of garden sheds\n\nDraft 3\n\n## 1 Scope\n")
    assert "### 2.1 Snow\n\n(1) Roofs shall carry snow.\n\n(2) **Slope** With" in text
    (picture,) = (tmp_path / "my text_pictures").iterdir()
    assert f"![Picture](my%20text_pictures/{picture.name})" in text


def test_pdf_export(rich, tmp_path):
    path = tmp_path / "export.pdf"
    assert write_pdf(rich, path, ExportOptions()) == 3
    reader = PdfReader(str(path))
    text = "\n".join(page.extract_text() for page in reader.pages)
    for part in ("XX 1000-1", "Contents", "2.1", "Snow", "Tiles", "Figure 2.1: A shed", "≤", "α"):
        assert part in text
    assert "Nobody knows." not in text and "$" not in text and "**" not in text
    titles = [reader.outline[0].title, reader.outline[-1][0].title]
    assert titles == ["1  Scope", "2.1  Snow"]
    assert sum(len(page.images) for page in reader.pages) >= 1


def test_pdf_with_a_very_high_merged_cell(rich, tmp_path):
    rows = "\n".join(f"| ^^ | row {i} |" for i in range(120))
    entries(rich)["1(1)"].node.body = f"| high | first |\n| --- | --- |\n{rows}"
    path = tmp_path / "high.pdf"
    write_pdf(rich, path, ExportOptions())
    text = "\n".join(page.extract_text() for page in PdfReader(str(path)).pages)
    assert "row 0" in text and "row 119" in text


def test_pdf_with_odd_content(standard, tmp_path):
    article = entries(standard)["1(1)"].node
    article.body = "A <b> & wrong $a_{b}_{c}$ ![Picture](picture:00)\n\n$$a_{b}_{c}$$ (1)"
    standard.sections[0].number = "9.9.9.9"  # jumps over levels
    write_pdf(standard, tmp_path / "odd.pdf", ExportOptions(rationale=True))
    text = PdfReader(str(tmp_path / "odd.pdf")).pages[-1].extract_text()
    assert "A <b> & wrong" in text and "Picture not shown" in text
