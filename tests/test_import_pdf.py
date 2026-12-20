import pytest
from docx import Document
from docx.shared import Inches
from reportlab.pdfgen.canvas import Canvas
from test_markup import png
from word_files import ROWS, make_comments, make_draft, make_pdf_comments

from normia.core import storage
from normia.core.importing.batch import import_all, inspect
from normia.core.importing.comments import read_comments
from normia.core.importing.word import ImportFailed
from normia.core.models import Decision
from normia.core.pictures import used_pictures

STAMP = "someone@example.org - 2026-02-03 10:00:00"


def contents(group):
    return [
        (c.label, c.clause, c.paragraph, c.kind, c.text, c.proposal, c.observations, c.decision)
        for c in group.comments
    ]


def test_the_pdf_gives_the_same_as_the_word_table(tmp_path):
    make_comments(tmp_path / "table.docx")
    make_pdf_comments(tmp_path / "table.pdf", stamp=STAMP)
    found = read_comments(tmp_path / "table.pdf")
    assert contents(found) == contents(read_comments(tmp_path / "table.docx"))
    assert found.date == "2026-02-03"
    assert found.saved


def test_a_row_cut_by_the_page_is_one_comment(tmp_path):
    words = [f"word{i}" for i in range(200)]
    cut = ("XA-002", "", "1", "(1)", "te", " ".join(words[:120]), "Shorter.", "(1)")
    rest = [("", "", "", "", "", " ".join(words[120:]), "", ""), ROWS[2]]
    make_pdf_comments(tmp_path / "table.pdf", [ROWS[0], cut], STAMP, rest=rest)
    found = read_comments(tmp_path / "table.pdf")
    assert [c.label for c in found.comments] == ["XA-001", "XA-002", "XB-003"]
    assert found.comments[1].text == " ".join(words)  # no title and no stamp inside


def test_pdf_files_that_cannot_be_used(tmp_path):
    path = tmp_path / "file.pdf"
    path.write_bytes(b"not a PDF")
    with pytest.raises(ImportFailed, match="cannot be read"):
        inspect(path)
    canvas = Canvas(str(path))
    canvas.rect(10, 10, 100, 100)
    canvas.save()
    with pytest.raises(ImportFailed, match="scanned"):
        inspect(path)
    make_pdf_comments(path, lines=False)
    with pytest.raises(ImportFailed, match="Drafts can only be imported from Word"):
        inspect(path)


def test_the_word_table_completes_the_unanswered_pdf(tmp_path):
    make_draft(tmp_path / "draft.docx")
    make_pdf_comments(tmp_path / "sent.pdf", [(*row[:7], "") for row in ROWS])
    make_comments(tmp_path / "answered.docx")
    document = Document(str(tmp_path / "answered.docx"))
    cell = document.tables[0].cell(4, 6)
    (tmp_path / "shed.png").write_bytes(png())
    cell.paragraphs[0].add_run().add_picture(str(tmp_path / "shed.png"), width=Inches(1))
    document.save(str(tmp_path / "answered.docx"))

    sources = [inspect(tmp_path / name) for name in ("draft.docx", "sent.pdf")]
    (group,) = import_all(sources).standard.comment_rounds
    assert {c.decision for c in group.comments} == {Decision.OPEN}

    sources.append(inspect(tmp_path / "answered.docx"))
    for first, second in (("2026-01", "2026-02"), ("2026-02", "2026-01")):
        sources[1].saved, sources[2].saved = first, second
        standard = import_all(sources).standard
        (group,) = standard.comment_rounds
        assert group.comments[2].decision is Decision.PARTLY_ACCEPTED
        assert not any(c.history for c in group.comments)
        assert "](picture:" in group.comments[3].proposal
        storage.save(standard, tmp_path / "test.json")
        again = storage.load(tmp_path / "test.json").standard
        assert used_pictures(again) and used_pictures(again) <= set(again.pictures)
