import pytest
from docx import Document
from test_markup import png
from word_files import make_comments, make_draft

from normia.core import comments, outline
from normia.core.comments import View
from normia.core.importing.comments import import_comments, read_decision
from normia.core.importing.draft import CHECK_TAG, import_draft
from normia.core.importing.word import Changes, ImportFailed
from normia.core.models import Decision


@pytest.fixture
def draft(tmp_path):
    path = tmp_path / "draft.docx"
    make_draft(path)
    return path


@pytest.fixture
def table(tmp_path):
    path = tmp_path / "comments.docx"
    make_comments(path)
    return path


def articles(standard):
    return {outline.reference(e): e.node for e in outline.walk(standard) if hasattr(e.node, "body")}


def test_draft_becomes_a_tree(draft):
    result = import_draft(draft)
    standard = result.standard
    assert (standard.code, standard.title) == ("prEN 99999-1", "Design of garden sheds")
    quoted = [outline.reference(e) for e in outline.walk(standard)]
    assert quoted == ["prEN 99999-1", "1", "1(1)", "2", "2.1", "2.1(1)", "2.1(2)"]
    scope = articles(standard)["1(1)"]
    assert scope.body == "This document applies to sheds."
    assert scope.notes == "NOTE 1\tA dog house is a small shed."


def test_symbols_indices_formulas_and_tables(draft):
    article = articles(import_draft(draft).standard)["2.1(2)"]
    assert article.body.split("\n\n") == [
        "The slope shall exceed $α_{min}$.",
        r"$$s=\frac{a}{b}$$ (2.1)",
        "Table 2.1: Roof slopes",
        "| Roof | Slope |\n| --- | --- |\n| Tiles | 20 |",
    ]


def test_both_sides_of_tracked_changes(draft):
    before = import_draft(draft, Changes.ORIGINAL)
    assert before.tracked_changes == 2
    assert articles(before.standard)["2.1(2)"].body.startswith("The slope may exceed")


def test_doubtful_parts_are_reported_and_tagged(draft):
    result = import_draft(draft)
    article = articles(result.standard)["2.1(2)"]
    assert article.tags == [CHECK_TAG]
    assert [r.message for r in result.remarks if r.node_id == article.id] == [
        "2.1(2): formula (2.1) should be compared with the source"
    ]
    assert any("prEN 99999-1:2026" in r.message for r in result.remarks)  # the cover


@pytest.mark.parametrize("importer", [import_draft, lambda p: import_comments(p, None)])
def test_other_files_are_refused(tmp_path, importer):
    path = tmp_path / "old.docx"
    path.write_bytes(b"not a Word file")
    with pytest.raises(ImportFailed, match="docx"):
        importer(path)


def test_file_without_comments_is_refused(draft):
    with pytest.raises(ImportFailed, match="No comments"):
        import_comments(draft, import_draft(draft).standard)


def test_comments_find_their_place_and_decision(draft, table):
    standard = import_draft(draft).standard
    found = import_comments(table, standard)
    names = {e.node.id: outline.reference(e) for e in outline.walk(standard)}
    assert [
        (c.label, c.member, [names[t] for t in c.targets], c.place_is_certain, c.decision)
        for c in found.comments
    ] == [
        ("XA-001", "XA", ["prEN 99999-1"], True, Decision.ACCEPTED),
        ("XA-002", "XA", ["1(1)"], True, Decision.ACCEPTED),
        ("XB-003", "XB", ["2.1(2)"], True, Decision.PARTLY_ACCEPTED),
        ("XB-004", "XB", ["2.1(2)"], True, Decision.REFUSED),
        ("XB-005", "XB", ["2.1"], False, Decision.TO_CHECK),
        ("XC-006", "XC", ["2.1"], False, Decision.TO_CHECK),
    ]
    assert found.comments[2].observations == "(2)\nUse 8, see 1.1(1)"


@pytest.mark.parametrize(
    ("text", "decision"),
    [
        ("(1)\nsee 4.2(3)", Decision.ACCEPTED),
        ("(2), see XX-016", Decision.PARTLY_ACCEPTED),
        ("(3), because (1) is wrong", Decision.REFUSED),
        ("Accepeted\nwith thanks", Decision.ACCEPTED),
        ("Not accepted", Decision.REFUSED),
        ("To be discussed:\nAccepted", Decision.OPEN),
        ("see 4.2.1(3)", Decision.TO_CHECK),
        ("", Decision.TO_CHECK),
    ],
)
def test_decisions(text, decision):
    assert read_decision(text) is decision


def test_views_counts_and_placing(draft, table):
    standard = import_draft(draft).standard
    standard.comment_rounds.append(import_comments(table, standard))
    nodes = {outline.reference(e): e.node for e in outline.walk(standard)}
    snow, slope = nodes["2.1"], nodes["2.1(2)"]
    assert len(comments.comments_in(standard, standard.id)) == 6
    assert len(comments.comments_in(standard, snow.id)) == 4
    assert len(comments.comments_in(standard, snow.id, View.REFUSED)) == 1
    to_place = comments.comments_in(standard, slope.id, View.PLACE_TO_CHECK)
    assert [c.label for c in to_place] == ["XB-005", "XC-006"]
    comments.place(to_place[0], slope.id)
    counts = comments.count_comments(standard)
    assert (counts[standard.id], counts[snow.id], counts[slope.id]) == (6, 4, 3)


def test_comments_survive_the_deletion_of_their_paragraph(draft, table):
    standard = import_draft(draft).standard
    standard.comment_rounds.append(import_comments(table, standard))
    entry = next(e for e in outline.walk(standard) if outline.reference(e) == "2.1(2)")
    outline.remove(entry)
    comments.release_lost_places(standard)
    lost = [c for c in comments.all_comments(standard) if not c.targets]
    assert [c.label for c in lost] == ["XB-003", "XB-004"]
    assert not any(c.place_is_certain for c in lost)


def test_pictures_come_with_the_draft(tmp_path):
    path = tmp_path / "pictures.docx"
    make_draft(path, png())
    standard = import_draft(path).standard
    (key,) = standard.pictures
    assert standard.pictures[key].width == 96
    body = articles(standard)["1(1)"].body
    assert body.endswith(f"![Picture](picture:{key})\n\nFigure 1.1: A shed")


def test_an_index_cut_in_two_by_word(tmp_path):
    document = Document()
    document.add_heading("Title", 1)
    paragraph = document.add_paragraph("(1) At T")
    for text in ("27", "J"):
        paragraph.add_run(text).font.subscript = True
    paragraph.add_run("2").font.superscript = True
    document.save(str(tmp_path / "index.docx"))
    (article,) = import_draft(tmp_path / "index.docx").standard.sections[0].articles
    assert article.body == "At $T_{27J}^{2}$"


def test_merged_cells_are_marked(tmp_path):
    document = Document()
    document.add_heading("Title", 1)
    table = document.add_table(rows=2, cols=3)
    for i, cell in enumerate(c for row in table.rows for c in row.cells):
        cell.text = str(i)
    table.cell(0, 1).merge(table.cell(0, 2)).text = "wide"
    table.cell(0, 0).merge(table.cell(1, 0)).text = "high"
    document.save(str(tmp_path / "table.docx"))
    (article,) = import_draft(tmp_path / "table.docx").standard.sections[0].articles
    assert article.body == "| high | wide ||\n| --- | --- | --- |\n| ^^ | 4 | 5 |"
