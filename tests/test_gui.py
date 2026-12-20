import pytest
from PySide6.QtWidgets import QMessageBox

from normia.core import outline, storage
from normia.core.models import Article, Section, Standard
from normia.gui.main_window import MainWindow


@pytest.fixture
def window(qtbot, standard, tmp_path):
    path = tmp_path / "sheds.json"
    storage.save(standard, path)
    created = MainWindow()
    qtbot.addWidget(created, before_close_func=lambda w: w.setWindowModified(False))
    created.show()
    assert created.open_path(path)
    return created


def select(window, quoted):
    entry = next(e for e in outline.walk(window.standard) if outline.reference(e) == quoted)
    window.tree.select(entry.node.id)
    return entry


def answer(monkeypatch, button):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: button)


def test_edit_save_and_reload(window, qtbot):
    select(window, "2.1(2)")
    fields = window.editor.forms[Article].fields
    fields["body"].setPlainText("The slope shall exceed $10°$.")
    fields["notes"].setPlainText("NOTE: steeper is better.")
    fields["rationale"].setPlainText("Leaks reported.")
    fields["tags"].clear()
    qtbot.keyClicks(fields["tags"], "slope, water")
    assert window.isWindowModified()
    assert "(2)  The slope shall exceed" in window.tree.view.currentIndex().data()
    window.save_action.trigger()
    assert not window.isWindowModified()
    saved = storage.load(window.path).standard.sections[1].sections[0].articles[1]
    assert saved.body == "The slope shall exceed $10°$."
    assert saved.notes == "NOTE: steeper is better."
    assert saved.rationale == "Leaks reported."
    assert saved.tags == ["slope", "water"]


def test_looking_around_is_not_an_edit(window):
    before = storage.dumps(window.standard)
    for entry in list(outline.walk(window.standard)):
        window.tree.select(entry.node.id)
    assert not window.isWindowModified()
    assert storage.dumps(window.standard) == before


def test_build_a_document_from_nothing(window):
    window.new_action.trigger()
    assert window.path is None
    assert not window.add_article_action.isEnabled()
    window.add_section_action.trigger()
    window.add_subsection_action.trigger()
    window.add_article_action.trigger()
    window.add_article_action.trigger()
    window.add_section_action.trigger()
    quoted = [outline.reference(e) for e in outline.walk(window.standard)]
    assert quoted == ["", "1", "1.1", "1.1(1)", "1.1(2)", "1.2"]


def test_search_filters_the_tree(window):
    window.tree.search.setText("slope")
    root = window.tree.view.model().index(0, 0)
    model = window.tree.view.model()
    assert model.rowCount(root) == 1
    snow = model.index(0, 0, model.index(0, 0, root))
    assert model.rowCount(snow) == 1
    window.tree.search.setText("nothing like this")
    assert window.editor.currentWidget() is window.editor._empty
    # Adding from there is impossible, going to a hidden node clears the search.
    select(window, "1(1)")
    assert window.tree.search.text() == ""


def test_editing_under_a_search_keeps_the_form(window):
    window.tree.search.setText("slope")
    entry = select(window, "2.1(2)")
    window.editor.forms[Article].fields["body"].setPlainText("No longer found.")
    assert entry.node.body == "No longer found."
    assert window.tree.selected_id() == entry.node.id


def test_delete_asks_first(window, monkeypatch):
    select(window, "2")
    answer(monkeypatch, QMessageBox.StandardButton.No)
    window.delete_action.trigger()
    assert len(window.standard.sections) == 2
    answer(monkeypatch, QMessageBox.StandardButton.Yes)
    window.delete_action.trigger()
    assert len(window.standard.sections) == 1
    assert window.tree.selected_id() == window.standard.id
    assert not window.delete_action.isEnabled()


def test_unsaved_changes_are_protected(window, monkeypatch):
    select(window, "1")
    window.editor.forms[Section].fields["title"].textEdited.emit("Field")
    answer(monkeypatch, QMessageBox.StandardButton.Cancel)
    window.new_action.trigger()
    assert window.path is not None
    assert not window.close()
    answer(monkeypatch, QMessageBox.StandardButton.Save)
    window.new_action.trigger()
    assert window.path is None


def test_bad_file_keeps_the_open_document(window, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[2]))
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    assert not window.open_path(bad)
    assert "not a normia standard" in shown[0]
    assert window.standard.code == "XX 1000-1"


def test_issues_lead_to_the_node(window):
    entry = select(window, "2.1(2)")
    entry.node.number = "1"
    window.check()
    assert window.issues_button.text() == "2 numbering issues"
    window.tree.select(window.standard.id)
    window.issues_button.menu().actions()[1].trigger()
    assert window.tree.selected_id() == entry.node.id


def test_window_starts_empty(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.windowTitle() == "Untitled[*] – normia"
    assert isinstance(window._entry.node, Standard)
