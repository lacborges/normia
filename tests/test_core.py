import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from normia.core import outline, storage
from normia.core.checks import check_numbering
from normia.core.models import Article, Section, Standard

SCHEMAS = Path(__file__).parent / "data" / "schemas"


def by_reference(standard, quoted):
    return next(e for e in outline.walk(standard) if outline.reference(e) == quoted)


def test_core_does_not_import_qt():
    code = (
        "import pkgutil, importlib, sys, normia.core as c\n"
        "for m in pkgutil.walk_packages(c.__path__, 'normia.core.'):\n"
        "    importlib.import_module(m.name)\n"
        "sys.exit(any(n.startswith('PySide6') for n in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_tags_are_trimmed_and_unique():
    assert Article(tags=[" snow", "Snow", "", "wind"]).tags == ["snow", "wind"]


def test_duplicate_ids_are_refused():
    article = Article()
    with pytest.raises(ValidationError, match="more than once"):
        Standard(sections=[Section(articles=[article, article])])


def test_walk_is_in_reading_order(standard):
    quoted = [outline.reference(e) for e in outline.walk(standard)]
    assert quoted == ["XX 1000-1", "1", "1(1)", "2", "2.1", "2.1(1)", "2.1(2)"]


def test_new_nodes_get_the_next_number(standard):
    roofs = by_reference(standard, "2").node
    snow = by_reference(standard, "2.1").node
    assert outline.add_section(standard).number == "3"
    assert outline.add_section(roofs).number == "2.2"
    added = outline.add_article(snow, after=snow.articles[0])
    assert added.number == "3"
    assert [a.number for a in snow.articles] == ["1", "3", "2"]


def test_move_and_remove(standard):
    entry = by_reference(standard, "2.1(1)")
    assert not outline.can_move(entry, -1)
    outline.move(entry, 1)
    assert [a.number for a in entry.parent.articles] == ["2", "1"]
    outline.remove(entry)
    assert [a.number for a in entry.parent.articles] == ["2"]


def test_search_covers_reference_text_and_tags(standard):
    entry = by_reference(standard, "2.1(1)")
    for query in ("2.1(1)", "SNOW carry", "loads", ""):
        assert outline.matches(entry, query)
    assert not outline.matches(entry, "snow wind")


def test_numbering_issues(standard):
    assert check_numbering(standard) == []
    snow = by_reference(standard, "2.1").node
    snow.articles[1].number = "1"
    snow.sections.append(Section(number="7.1"))
    snow.sections.append(Section())
    messages = [issue.message for issue in check_numbering(standard)]
    assert messages == [
        "2.1(1) is used 2 times",
        "2.1(1) is used 2 times",
        "7.1 does not belong under 2.1",
        "Section without a number in 2.1",
    ]


def test_save_and_load_round_trip(standard, tmp_path):
    path = tmp_path / "é.json"
    storage.save(standard, path)
    storage.save(standard, path)
    assert storage.load(path) == storage.Loaded(standard)
    assert [p.name for p in tmp_path.iterdir()] == ["é.json"]


def test_failed_save_keeps_the_old_file(standard, tmp_path, monkeypatch):
    path = tmp_path / "a.json"
    path.write_text("old")

    def full_disk(_):
        raise OSError("disk full")

    monkeypatch.setattr(storage.os, "fsync", full_disk)
    with pytest.raises(OSError):
        storage.save(standard, path)
    assert path.read_text() == "old"
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"kind": "other"}, "not a normia standard"),
        ({"schema": 999}, "update normia"),
        ({"schema": None}, "missing or wrong"),
        ({"standard": {"surprise": 1}}, "not valid"),
        ({"standard": []}, "no standard"),
    ],
)
def test_wrong_files_are_refused(standard, change, message):
    content = json.loads(storage.dumps(standard)) | change
    with pytest.raises(storage.FormatError, match=message):
        storage.loads(json.dumps(content))


def test_older_versions_are_translated(standard, monkeypatch):
    current = storage.SCHEMA
    monkeypatch.setattr(storage, "SCHEMA", current + 1)
    monkeypatch.setitem(
        storage.TRANSLATIONS,
        current,
        lambda c: {**c, "standard": {**c["standard"], "edition": "translated"}},
    )
    content = json.loads(storage.dumps(standard)) | {"schema": current}
    loaded = storage.loads(json.dumps(content))
    assert loaded.upgraded_from == current
    assert loaded.standard.edition == "translated"


def test_every_released_format_still_loads():
    files = sorted(SCHEMAS.glob("*.json"))
    assert [f.name for f in files] == [
        f"{storage.KIND}_v{n}.json" for n in range(1, storage.SCHEMA + 1)
    ]
    for file in files:
        assert len(list(outline.walk(storage.load(file).standard))) > 3
