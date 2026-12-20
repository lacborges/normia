import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QInputDialog, QMessageBox
from test_markup import png
from word_files import ROWS, make_comments, make_draft

from normia.core import outline, storage
from normia.core.comments import View
from normia.core.importing.word import Changes
from normia.core.models import Article, Decision, Section, Standard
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


@pytest.fixture
def imported(qtbot, tmp_path, monkeypatch):
    make_draft(tmp_path / "draft.docx")
    make_comments(tmp_path / "comments.docx")
    monkeypatch.setattr(MainWindow, "_ask_changes", lambda _: Changes.ACCEPTED)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: w.setWindowModified(False))
    window.show()
    window.import_draft_from(tmp_path / "draft.docx")
    assert not window.comments.isVisible()
    window.import_comments_from(tmp_path / "comments.docx")
    return window


def labels(window):
    return [comment.label for comment in window.comments._shown]


def test_import_report_leads_to_the_paragraph(imported):
    assert imported.isWindowModified()
    assert imported.path is None
    points = imported.report.list
    points.itemClicked.emit(points.item(0))
    assert outline.reference(imported._entry) == "2.1(2)"


def test_comments_follow_the_selection(imported):
    assert imported.comments.isVisible()
    assert len(labels(imported)) == 6
    select(imported, "2.1(2)")
    assert labels(imported) == ["XB-003", "XB-004"]
    index = imported.tree.view.currentIndex()
    assert index.siblingAtColumn(1).data() == "2"
    assert "Too flat." in imported.comments.details.toPlainText()


def test_place_a_comment_by_hand(imported):
    panel = imported.comments
    panel.view.setCurrentText(View.PLACE_TO_CHECK.value)
    assert labels(imported) == ["XB-005", "XC-006"]
    entry = select(imported, "2.1(1)")
    assert panel.current().label == "XB-005"
    panel.place_button.click()
    assert labels(imported) == ["XC-006"]
    assert panel.current().label == "XC-006"
    panel.view.setCurrentText(View.ALL.value)
    assert labels(imported) == ["XB-005"]
    assert panel.current().targets == [entry.node.id]


def test_correct_a_decision(imported):
    panel = imported.comments
    select(imported, "2.1(2)")
    panel.decision.setCurrentIndex(panel.decision.findData(Decision.OPEN))
    panel.decision.activated.emit(0)
    assert panel._shown[0].decision is Decision.OPEN
    assert panel.list.topLevelItem(0).text(4) == "open"


def test_comments_are_saved(imported, tmp_path):
    imported._save_to(tmp_path / "saved.json")
    assert storage.load(tmp_path / "saved.json").standard == imported.standard
    imported.new_action.trigger()
    assert not imported.comments.isVisible()


def test_failed_import_keeps_the_document(window, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[2]))
    (tmp_path / "bad.docx").write_bytes(b"no")
    window.import_draft_from(tmp_path / "bad.docx")
    window.import_comments_from(tmp_path / "bad.docx")
    assert len(shown) == 2
    assert window.standard.code == "XX 1000-1"


@pytest.fixture
def with_earlier(imported, tmp_path, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("First draft", True))
    # Choose the earlier draft, whichever position it has.
    monkeypatch.setattr(
        QInputDialog,
        "getItem",
        lambda *a: (next(name for name in a[3] if name.startswith("First draft")), True),
    )
    monkeypatch.setattr(MainWindow, "_ask_changes", lambda _: Changes.ORIGINAL)
    imported.import_earlier_from(tmp_path / "draft.docx")
    return imported


def test_earlier_draft_shows_the_changes(with_earlier):
    window = with_earlier
    assert window.side.currentWidget() is window.versions
    select(window, "2.1(2)")
    text = window.versions.toPlainText()
    assert "First draft" in text
    assert "mayshall" in text  # removed and added
    select(window, "2.1(1)")
    assert "No change" in window.versions.toPlainText()


def test_separate_from_the_earlier_draft(with_earlier):
    select(with_earlier, "2.1(2)")
    with_earlier.versions.anchorClicked.emit(QUrl("separate:1"))
    assert "not found in an earlier draft" in with_earlier.versions.toPlainText()


def test_comments_on_the_earlier_draft(with_earlier, tmp_path):
    rows = [("XD-001", "", "2.1", "(2)", "te", "A new remark.", "", "(1)")]
    make_comments(tmp_path / "old.docx", rows)
    with_earlier.import_comments_from(tmp_path / "old.docx")
    assert with_earlier.side.currentWidget() is with_earlier.comments
    select(with_earlier, "2.1(2)")
    assert "XD-001" in labels(with_earlier)
    panel = with_earlier.comments
    panel.list.setCurrentItem(panel.list.topLevelItem(labels(with_earlier).index("XD-001")))
    assert "The slope may exceed" in panel.details.toPlainText()


def test_another_copy_of_the_table_updates_the_decisions(imported, tmp_path):
    changed = [(*row[:7], "(4)") if row[0] == "XB-003" else row for row in ROWS]
    make_comments(tmp_path / "copy.docx", changed)
    imported.import_comments_from(tmp_path / "copy.docx")
    assert len(imported.standard.comment_rounds) == 1
    select(imported, "2.1(2)")
    assert imported.comments.current().decision is Decision.OPEN
    assert "Earlier decision: partly accepted" in imported.comments.details.toPlainText()


def test_preview_shows_formulas_and_pictures(window, tmp_path):
    (tmp_path / "shed.png").write_bytes(png())
    select(window, "2.1(2)")
    window.insert_picture_from(tmp_path / "shed.png")
    body = window.editor.forms[Article].fields["body"]
    assert "](picture:" in body.toPlainText()
    body.setPlainText(body.toPlainText() + "\n\n$$s=\\frac{a}{b}$$ (2.1)\n\nand $\\frac{1}{2}$ m")
    window.centre.setCurrentWidget(window.preview)
    html = window.preview.toHtml()
    assert html.count("<img") == 3
    formula = html[html.index("formula:") :]
    address = "display-" + formula[: formula.index('"')]
    image = window.preview.loadResource(2, QUrl(address))
    assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(20))
    select(window, "2")
    assert "Snow" in window.preview.toPlainText()


def test_wrong_formula_is_shown_in_the_preview(window):
    entry = select(window, "2.1(2)")
    entry.node.body = "$a_{\\x}_{b}$"
    window.centre.setCurrentWidget(window.preview)
    assert "<img" in window.preview.toHtml()


def test_unreadable_picture_is_refused(window, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[2]))
    (tmp_path / "bad.png").write_bytes(b"no")
    select(window, "2.1(2)")
    window.insert_picture_from(tmp_path / "bad.png")
    assert shown and not window.isWindowModified()
