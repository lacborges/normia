"""Undo, settings, overview and the import of several files."""

import os

import pytest
from docx import Document
from word_files import ROWS, make_comments, make_draft

from normia.core import outline
from normia.core.annexes import add_annex
from normia.core.importing.batch import import_all, inspect
from normia.core.importing.word import ImportFailed
from normia.core.models import Comment, CommentRound, Decision, Observation, Picture
from normia.core.overview import Task, by_clause, by_member, tasks
from normia.core.settings import Settings, load_settings, save_settings, settings_path
from normia.core.undo import UndoHistory


def test_undo_and_redo(standard):
    history = UndoHistory(standard)
    assert history.is_saved and not history.can_undo
    standard.title = "One"
    assert history.remember(standard)
    assert not history.remember(standard)
    standard.title = "Two"
    history.remember(standard)
    assert not history.is_saved
    standard = history.undo(standard)
    assert standard.title == "One"
    standard = history.undo(standard)
    assert standard.title == "Design of garden sheds"
    assert history.is_saved and not history.can_undo
    standard = history.redo(standard)
    assert standard.title == "One"
    standard.title = "Other"
    history.remember(standard)
    assert not history.can_redo


def test_undo_keeps_pictures_and_has_a_limit(standard):
    history = UndoHistory(standard, limit=3)
    standard.pictures["ab"] = Picture(media_type="image/png", data="AAAA")
    for number in range(6):
        standard.title = str(number)
        history.remember(standard)
    for _ in range(3):
        standard = history.undo(standard)
    assert (standard.title, history.can_undo) == ("2", False)
    assert "ab" in standard.pictures


def test_settings(tmp_path):
    settings = load_settings()
    for number in range(12):
        settings.add_recent(tmp_path / f"{number}.json")
    settings.add_recent(tmp_path / "5.json")
    settings.theme = "dark"
    save_settings(settings)
    found = load_settings()
    assert found == settings
    assert len(found.recent) == 10
    assert found.recent[0] == str((tmp_path / "5.json").resolve())
    settings_path().write_text("{damaged")
    assert load_settings() == Settings()
    assert os.environ["NORMIA_CONFIG_DIR"] in str(settings_path())


def test_overview(standard):
    assert tasks(standard) == {}
    roofs = standard.sections[1]
    snow = roofs.sections[0]
    snow.articles[1].number = "1"
    snow.articles[0].tags = ["import-check"]
    standard.comment_rounds = [
        CommentRound(
            comments=[
                Comment(member="XA", decision=Decision.OPEN, targets=[snow.id]),
                Comment(
                    member="XA",
                    decision=Decision.ACCEPTED,
                    targets=[roofs.id],
                    place_is_certain=True,
                ),
                Comment(member="XB"),
            ]
        )
    ]
    standard.observations = [Observation(targets=[snow.id])]
    snow.national_choice = True
    add_annex(standard, "XA")
    assert tasks(standard) == {
        Task.IMPORT: 1,
        Task.NUMBERING: 2,
        Task.PLACES: 2,
        Task.DECISIONS: 1,
        Task.OPEN_COMMENTS: 1,
        Task.NO_EFFECT: 1,
        Task.OBSERVATIONS: 1,
        Task.CHOICES: 1,
    }
    scope, second = by_clause(standard)
    assert (scope.comments, scope.observations) == (0, 0)
    assert (second.comments, second.open_comments, second.observations) == (2, 1, 1)
    members = by_member(standard)
    assert list(members) == ["XA", "XB"]
    assert members["XA"][Decision.ACCEPTED] == 1


def saved_on(path, year):
    """Word files remember when they were saved."""
    document = Document(str(path))
    document.core_properties.modified = document.core_properties.modified.replace(year=year)
    document.save(str(path))


def test_import_of_several_files(tmp_path):
    for name, year in (("new", 2025), ("old", 2021)):
        make_draft(tmp_path / f"{name}.docx")
        saved_on(tmp_path / f"{name}.docx", year)
    make_comments(tmp_path / "first.docx")
    saved_on(tmp_path / "first.docx", 2022)
    changed = [(*row[:7], "(4)") if row[0] == "XB-003" else row for row in ROWS]
    make_comments(tmp_path / "second.docx", changed)
    saved_on(tmp_path / "second.docx", 2023)

    sources = [inspect(path) for path in sorted(tmp_path.glob("*.docx"))]
    assert {s.name: s.is_comments for s in sources} == {
        "first": True,
        "new": False,
        "old": False,
        "second": True,
    }
    result = import_all(sources)
    standard = result.standard
    assert standard.version == "new"
    assert [b.title for b in standard.baselines] == ["old"]
    (group,) = standard.comment_rounds  # the second table is a copy of the first
    assert group.baseline_id == standard.baselines[0].id  # the last version before it
    changed = next(c for c in group.comments if c.label == "XB-003")
    assert changed.decision is Decision.OPEN
    assert [h.decision for h in changed.history] == [Decision.PARTLY_ACCEPTED]
    ids = {e.node.id for e in outline.walk(standard)}
    assert all(set(c.targets) <= ids for c in group.comments)
    assert len(result.messages) == 4


def test_import_needs_a_text(tmp_path):
    make_comments(tmp_path / "table.docx")
    with pytest.raises(ValueError, match="version"):
        import_all([inspect(tmp_path / "table.docx")])
    (tmp_path / "bad.docx").write_bytes(b"no")
    with pytest.raises(ImportFailed):
        inspect(tmp_path / "bad.docx")
