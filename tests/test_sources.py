"""Every import records the file it came from, and the file can be found again."""

import shutil

from word_files import make_comments, make_draft, make_pdf_comments

from normia.core import storage
from normia.core.annexes import copy_for_country
from normia.core.baselines import add_earlier_draft, add_newer_version, save_version
from normia.core.comments import add_round, update_round
from normia.core.importing.batch import import_all, inspect
from normia.core.importing.comments import read_comments
from normia.core.importing.draft import import_draft
from normia.core.importing.source import find_file, fingerprint
from normia.core.importing.word import Changes
from normia.core.models import NationalAnnex


def test_a_draft_records_its_file_but_not_its_folder(tmp_path):
    path = tmp_path / "private folder" / "Shed draft.docx"
    path.parent.mkdir()
    make_draft(path)
    source = import_draft(path, Changes.ORIGINAL).standard.source
    assert source.file == "Shed draft.docx" and source.kind == "Word draft"
    assert source.size == path.stat().st_size and source.sha256 == fingerprint(path)
    assert len(source.sha256) == 64 and source.imported and source.saved
    assert "private folder" not in storage.dumps(import_draft(path).standard)


def test_tracked_changes_and_remarks_are_recorded(tmp_path):
    path = tmp_path / "draft.docx"
    make_draft(path)
    draft = import_draft(path, Changes.ORIGINAL)
    source = draft.standard.source
    if draft.tracked_changes:
        assert source.options.startswith("Text before its")
    assert source.remarks == [remark.message for remark in draft.remarks]


def test_versions_keep_their_source(tmp_path):
    first, second, old = tmp_path / "first.docx", tmp_path / "second.docx", tmp_path / "old.docx"
    for path in (first, second, old):
        make_draft(path)
    standard = import_draft(first).standard
    standard.version_date = "2026-01-01"
    add_newer_version(standard, import_draft(second).standard, "Second", "2026-02-01", "First")
    assert standard.source.file == "second.docx"
    assert standard.baselines[-1].source.file == "first.docx"
    add_earlier_draft(standard, import_draft(old).standard, "Older", "2025-01-01")
    assert standard.baselines[0].source.file == "old.docx"
    save_version(standard, "Edited", "by hand", "2026-03-01")
    assert standard.baselines[-1].source.file == "second.docx"
    again = storage.loads(storage.dumps(standard)).standard
    assert [b.source.file for b in again.baselines] == ["old.docx", "first.docx", "second.docx"]


def test_each_copy_of_a_comment_table_is_recorded(tmp_path):
    make_draft(tmp_path / "draft.docx")
    make_pdf_comments(tmp_path / "sent.pdf")
    make_comments(tmp_path / "answered.docx")
    standard = import_draft(tmp_path / "draft.docx").standard
    group = read_comments(tmp_path / "sent.pdf")
    assert [s.kind for s in group.sources] == ["PDF comment table"]
    add_round(standard, group)
    update_round(standard, group, read_comments(tmp_path / "answered.docx"))
    assert [s.file for s in group.sources] == ["sent.pdf", "answered.docx"]
    assert group.sources[1].kind == "Word comment table"


def test_the_import_of_several_files_records_them_all(tmp_path):
    make_draft(tmp_path / "draft.docx")
    make_comments(tmp_path / "table.docx")
    result = import_all([inspect(tmp_path / "draft.docx"), inspect(tmp_path / "table.docx")])
    assert result.standard.source.file == "draft.docx"
    assert result.standard.comment_rounds[0].sources[0].file == "table.docx"


def test_a_country_does_not_get_the_sources(tmp_path):
    make_draft(tmp_path / "draft.docx")
    standard = import_draft(tmp_path / "draft.docx").standard
    annex = NationalAnnex(country="XA")
    standard.national_annexes = [annex]
    assert copy_for_country(standard, annex).source is None


def test_the_file_is_found_again_under_another_name(tmp_path):
    make_draft(tmp_path / "draft.docx")
    source = import_draft(tmp_path / "draft.docx").standard.source
    folder = tmp_path / "search" / "deeper"
    folder.mkdir(parents=True)
    shutil.copy(tmp_path / "draft.docx", folder / "renamed.docx")
    make_comments(folder / "other.docx")
    (folder / "same size.docx").write_bytes(b"x" * source.size)
    assert find_file(source, tmp_path / "search") == [folder / "renamed.docx"]
    source.sha256 = ""
    assert find_file(source, tmp_path / "search") == []
