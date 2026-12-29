import base64
import re

import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QMessageBox, QToolButton
from test_markup import png
from word_files import ROWS, make_comments, make_draft

from normia.core import outline, storage
from normia.core.comments import View
from normia.core.drafting import reasons
from normia.core.exports import ExportOptions
from normia.core.importing.source import fingerprint
from normia.core.importing.word import Changes
from normia.core.models import (
    Article,
    Choice,
    Decision,
    NationalAnnex,
    Picture,
    Purpose,
    Section,
    Standard,
    State,
)
from normia.core.observations import propose
from normia.core.overview import Task
from normia.core.settings import load_settings
from normia.gui.about import AboutDialog, normia_version
from normia.gui.annexes import AnnexDialog
from normia.gui.export_dialog import ExportDialog
from normia.gui.import_dialog import ImportDialog
from normia.gui.main_window import MainWindow
from normia.gui.manual import manual_path
from normia.gui.observations import ProposalDialog
from normia.gui.reasons import ReasonsDialog
from normia.gui.richtext import picture_png
from normia.gui.selftest import run_self_test
from normia.gui.sources import SourcesDialog
from normia.gui.theme import is_dark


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
    assert panel.list.topLevelItem(0).text(2) == "open"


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


# --- observations ------------------------------------------------------------------------


def test_record_an_observation(window):
    entry = select(window, "2.1(2)")
    window.add_observation_action.trigger()
    panel = window.observations
    panel.text.setPlainText("Too flat for tiles.")
    panel.author.textEdited.emit("")
    panel.purpose.setCurrentIndex(panel.purpose.findData(Purpose.CORRIGENDUM))
    panel.purpose.activated.emit(1)
    (observation,) = window.standard.observations
    assert observation.targets == [entry.node.id]
    assert observation.purpose is Purpose.CORRIGENDUM
    assert observation.text == "Too flat for tiles."
    assert observation.date
    assert window.isWindowModified()
    index = window.tree.view.currentIndex()
    assert index.siblingAtColumn(2).data() == "1"
    select(window, "1")
    assert panel.current() is None
    assert not panel.form.isEnabled()
    select(window, "2")
    assert panel.current() is observation
    assert observation.text == "Too flat for tiles."


def test_proposal_dialog(window):
    entry = select(window, "2.1(2)")
    window.add_observation()
    observation = window.standard.observations[0]
    dialog = ProposalDialog(entry.node, observation, "2.1(2)", {}, window)
    assert "No change" in dialog.changes.toPlainText()
    dialog.body.setPlainText("The slope shall exceed $5°$.")
    assert "shouldshall" in dialog.changes.toPlainText()
    propose(observation, entry.node, dialog.body.toPlainText(), "")
    window.observations.refresh()
    assert "shouldshall" in window.observations.proposal.toPlainText()
    window.editor.forms[Article].fields["body"].setPlainText("Another text.")
    window.check()
    assert "was changed after" in window.observations.proposal.toPlainText()
    dialog._reset()
    assert dialog.body.toPlainText() != "The slope shall exceed $5°$."


def test_observation_from_a_comment(imported):
    select(imported, "2.1(2)")
    panel = imported.comments
    panel.list.setCurrentItem(panel.list.topLevelItem(1))  # XB-004, refused
    panel.follow_button.click()
    (observation,) = imported.standard.observations
    assert imported.side.currentWidget() is imported.observations
    assert imported.observations.current() is observation
    assert observation.purpose is Purpose.THIRD_GENERATION
    assert "Wrong value." in observation.text and "Use 25." in observation.text
    panel.list.setCurrentItem(panel.list.topLevelItem(1))
    assert panel.follow_button.text() == "Show its observation"
    panel.follow_button.click()
    assert len(imported.standard.observations) == 1


def test_delete_an_observation(window, monkeypatch):
    select(window, "2.1(2)")
    window.add_observation()
    answer(monkeypatch, QMessageBox.StandardButton.Yes)
    window.observations.delete_button.click()
    assert window.standard.observations == []


def test_write_a_report(window, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "open.points"), "")
    )
    select(window, "2.1(2)")
    window.add_observation()
    reports = next(a for a in window.menuBar().actions() if a.text() == "&Reports")
    for action in reports.menu().actions():
        action.trigger()
    assert (tmp_path / "open.points.docx").exists()
    assert len(shown) == 5
    assert shown[-1].startswith("1 points")


def test_svg_pictures_become_png():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 5"><path d="M0 0 L9 4"/></svg>'
    picture = Picture(
        media_type="image/svg+xml", data=base64.b64encode(svg.encode()).decode(), width=100
    )
    assert picture_png(picture).startswith(b"\x89PNG")


# --- versions ----------------------------------------------------------------------------


def texts(monkeypatch, *values):
    waiting = list(values)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: (waiting.pop(0), True))


def test_import_a_newer_version(imported, tmp_path, monkeypatch):
    monkeypatch.setattr(MainWindow, "_ask_changes", lambda _: Changes.ORIGINAL)
    texts(monkeypatch, "Draft 1", "Draft 2")
    imported.standard.version_date = ""
    imported.import_newer_from(tmp_path / "draft.docx")
    panel = imported.history
    assert imported.centre.currentWidget() is panel
    assert [panel.list.topLevelItem(i).text(0) for i in range(panel.list.topLevelItemCount())] == [
        "Draft 2 (current text)",
        "Draft 1",
    ]
    assert panel.list.topLevelItem(0).text(2) == "1 changed"
    assert "shallmay" in panel.text.toPlainText()
    panel.changes.itemDoubleClicked.emit(panel.changes.topLevelItem(0), 0)
    assert outline.reference(imported._entry) == "2.1(2)"
    index = imported.tree.view.currentIndex()
    assert index.siblingAtColumn(3).data() == "changed"
    assert labels(imported) == ["XB-003", "XB-004"]  # the comments are still there


def test_save_as_a_version(window, monkeypatch):
    texts(monkeypatch, "Meeting", "What we agreed")
    window.save_version_action.trigger()
    entry = select(window, "1(1)")
    entry.node.body = "Other."
    window.check()
    assert window.tree.view.currentIndex().siblingAtColumn(3).data() == "changed"
    window.centre.setCurrentWidget(window.history)
    window.history.list.setCurrentItem(window.history.list.topLevelItem(1))
    assert window.history.note.text() == "What we agreed"
    window.history.name.setText("Meeting 1")
    window.history.name.textEdited.emit("")
    assert window.standard.baselines[0].title == "Meeting 1"


# --- national annexes --------------------------------------------------------------------


@pytest.fixture
def swiss(window):
    select(window, "2.1(2)")
    window.annexes.is_open.click()
    window.add_country_from(NationalAnnex(country="CH", code="SN XX/NA"))
    return window.standard.national_annexes[0]


def test_make_a_national_choice(window, swiss):
    entry = select(window, "2.1(2)")
    panel = window.annexes
    assert window.side.currentWidget() is panel
    assert panel.current().status is Choice.UNDECIDED
    panel.choice.setCurrentIndex(panel.choice.findData(Choice.NATIONAL))
    panel.choice.activated.emit(0)
    panel.text.setPlainText("Use $8°$.")
    assert swiss.choices[0].text == "Use $8°$."
    assert panel.list.topLevelItem(0).text(2) == "national choice"
    assert not panel.confirm_button.isVisible()

    window.editor.forms[Article].fields["body"].setPlainText("The slope shall exceed $6°$.")
    window.check()
    assert panel.confirm_button.isVisible()
    assert "shouldshall" in panel.warning.toPlainText()
    window.centre.setCurrentWidget(window.choices)
    assert "1 must be checked" in window.choices.hint.text()
    panel.confirm_button.click()
    assert not panel.confirm_button.isVisible()
    select(window, "1(1)")
    window.choices.table.cellClicked.emit(0, 0)
    assert window._entry.node.id == entry.node.id


def test_national_information_anywhere(window, swiss):
    select(window, "1(1)")
    assert window.annexes.current() is None
    window.annexes.information_button.click()
    assert swiss.choices[0].choice is Choice.INFORMATION
    assert window.annexes.current().place == "1(1)"
    assert not window.annexes.information_button.isEnabled()


def test_send_and_take_back(window, swiss, monkeypatch, tmp_path):
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    path = tmp_path / "ch.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    window.send_annex()
    sent = storage.load(path).standard
    sent.national_annexes[0].edition = "2027"
    storage.save(sent, path)
    questions = []

    def yes(*arguments):
        questions.append(arguments[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", yes)
    window.take_annex_from(path)
    assert "Edition" in questions[0]
    assert window.standard.national_annexes[0].edition == "2027"


def test_annex_dialog(window):
    annex = NationalAnnex(country="")
    dialog = AnnexDialog(annex, window)
    assert not dialog.ok.isEnabled()
    dialog.fields["country"].setText(" AT ")
    dialog.accept()
    assert annex.country == "AT"


# --- start, undo, going back, overview ---------------------------------------------------


def test_start_page(qtbot, standard, tmp_path):
    storage.save(standard, tmp_path / "sheds.json")
    first = MainWindow()
    qtbot.addWidget(first)
    assert first.pages.currentWidget() is first.start
    first.open_path(tmp_path / "sheds.json")
    assert first.pages.currentWidget() is first.splitter
    first.settings.recent.append(str(tmp_path / "gone.json"))
    first.close()

    second = MainWindow()
    qtbot.addWidget(second)
    second.show_start()
    assert second.start.recent.count() == 1  # the missing file is not offered
    second.start.recent.itemAt(0).widget().click()
    assert second.standard == standard


def test_undo_in_the_window(window, monkeypatch):
    before = storage.dumps(window.standard)
    entry = select(window, "2.1(2)")
    window.editor.forms[Article].fields["body"].setPlainText("Other text.")
    window.undo_action.trigger()
    assert storage.dumps(window.standard) == before
    assert not window.isWindowModified()
    assert window.tree.selected_id() == entry.node.id
    assert "slope" in window.editor.forms[Article].fields["body"].toPlainText()
    window.redo_action.trigger()
    assert window._entry.node.body == "Other text."
    window.undo_action.trigger()

    answer(monkeypatch, QMessageBox.StandardButton.Yes)
    select(window, "2")
    window.delete_action.trigger()
    window.add_section()
    assert [s.number for s in window.standard.sections] == ["1", "2"]
    window.undo_action.trigger()
    assert [s.number for s in window.standard.sections] == ["1"]
    window.undo_action.trigger()
    assert storage.dumps(window.standard) == before
    assert not window.undo_action.isEnabled()


def test_editing_goes_on_after_undo(window):
    select(window, "2.1(2)")
    body = window.editor.forms[Article].fields["body"]
    body.setPlainText("One.")
    window.undo()
    body.setPlainText("Two.")
    assert window.standard.sections[1].sections[0].articles[1].body == "Two."
    window.save_action.trigger()
    window.undo()
    assert window.isWindowModified()


def test_go_back_and_forward(window):
    select(window, "1(1)")
    select(window, "2.1(2)")
    window.back_action.trigger()
    assert outline.reference(window._entry) == "1(1)"
    window.back_action.trigger()
    assert not window.back_action.isEnabled()
    window.forward_action.trigger()
    window.forward_action.trigger()
    assert outline.reference(window._entry) == "2.1(2)"


def test_overview_leads_to_the_work(imported):
    imported.centre.setCurrentWidget(imported.overview)
    buttons = [
        imported.overview.tasks.itemAt(i).widget() for i in range(imported.overview.tasks.count())
    ]
    places = next(b for b in buttons if "place must be checked" in b.text())
    assert places.text().split()[0] == "2"
    places.click()
    assert labels(imported) == ["XB-005", "XC-006"]
    for task in Task:
        if task is not Task.NUMBERING:
            imported._do_task(task)
    imported.centre.setCurrentWidget(imported.overview)
    imported.overview.clauses.cellClicked.emit(1, 0)
    assert outline.reference(imported._entry) == "2"


def test_import_dialog(qtbot, tmp_path):
    make_draft(tmp_path / "draft.docx")
    make_comments(tmp_path / "table.docx")
    (tmp_path / "bad.docx").write_bytes(b"no")
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: w.setWindowModified(False))
    window.show()
    dialog = ImportDialog("", window)
    assert not dialog.ok.isEnabled()
    dialog.add([tmp_path / "table.docx"])
    assert not dialog.ok.isEnabled()
    dialog.add([tmp_path / "draft.docx", tmp_path / "table.docx", tmp_path / "bad.docx"])
    assert [s.is_comments for s in dialog.sources] == [False, True]
    assert "bad.docx" in dialog.message.text()
    dialog.table.cellWidget(0, 2).textEdited.emit("Draft 1")
    dialog.accept()
    window.import_sources(dialog.sources)
    assert window.standard.version == "Draft 1"
    assert len(window.standard.comment_rounds[0].comments) == 6
    assert window.centre.currentWidget() is window.overview
    assert "Draft 1: first version" in window.report.list.item(0).text()


def test_helpers_of_the_editor(window):
    select(window, "2.1(2)")
    form = window.editor.forms[Article]
    body = form.fields["body"]
    body.setPlainText("")
    button = next(b for b in form.findChildren(QToolButton) if b.toolTip() == "Fraction")
    button.click()
    body.insertPlainText("a")
    assert window._entry.node.body == "$\\frac{a}{}$"


def test_themes(window):
    window.set_theme("dark")
    assert is_dark()
    assert load_settings().theme == "dark"
    window.centre.setCurrentWidget(window.preview)
    select(window, "2.1(2)")
    window.set_theme("light")
    assert not is_dark()


def test_every_column_can_be_made_wide(window):
    window.resize(1100, 700)
    for panel in range(window.side.count()):
        window.side.setCurrentIndex(panel)
        for page in range(window.centre.count()):
            window.centre.setCurrentIndex(page)
            window.splitter.setSizes([560, 270, 270])
            assert window.splitter.sizes()[0] > 500
    window.resize(800, 700)
    assert window.tree.width() >= 220
    window._usual_widths()
    assert min(window.splitter.sizes()) >= 200


def test_hide_the_right_part(window):
    select(window, "2.1(2)")
    window.side_action.trigger()
    assert not window.side.isVisible()
    select(window, "1(1)")
    assert not window.side.isVisible()
    window.add_observation()  # what is needed comes back
    assert window.side.isVisible()
    assert window.side_action.isChecked()


# --- drafting cycle and export -----------------------------------------------------------


def test_put_a_proposal_into_the_text(window):
    entry = select(window, "2.1(2)")
    window.add_observation()
    panel = window.observations
    assert not panel.apply_button.isEnabled()
    propose(window.standard.observations[0], entry.node, "New wording.", "")
    panel.refresh()
    panel.apply_button.click()
    assert window.editor.forms[Article].fields["body"].toPlainText() == "New wording."
    assert "New wording." in window.tree.view.currentIndex().data()
    assert "in the standard since" in panel.proposal_title.text()
    assert not panel.apply_button.isEnabled()
    window.undo()
    assert window._entry.node.body != "New wording."
    assert panel.apply_button.isEnabled()


def test_apply_all_settled_proposals(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
    window.apply_action.trigger()
    assert "no settled proposal" in shown[0]
    entry = select(window, "2.1(2)")
    window.add_observation()
    observation = window.standard.observations[0]
    propose(observation, entry.node, "New wording.", "")
    observation.state = State.SETTLED
    answer(monkeypatch, QMessageBox.StandardButton.Yes)
    window._do_task(Task.TO_APPLY)
    assert entry.node.body == "New wording."


def test_reasons_of_a_change(imported, monkeypatch):
    texts(monkeypatch, "Draft 1", "")
    imported.save_version()
    entry = select(imported, "2.1(2)")
    entry.node.body = "Changed."
    imported.check()
    imported.centre.setCurrentWidget(imported.history)
    panel = imported.history
    assert panel.changes.topLevelItem(0).text(1) == "2 possible"
    version, before = panel.current()
    dialog = ReasonsDialog(reasons(imported.standard, entry.node.id, version, before), "x")
    # The accepted comment comes first, the refused one after it.
    assert "XB-003" in dialog.list.item(0).text()
    dialog.list.item(0).setCheckState(Qt.CheckState.Checked)
    panel.set_reasons(panel._change(), dialog.chosen("comment"), [], "")
    assert panel.changes.topLevelItem(0).text(1) == "XB-003"
    imported.comments.refresh()
    comments = imported.comments
    comments.list.setCurrentItem(comments.list.topLevelItem(0))
    assert "Led to a change" in comments.details.toPlainText()


@pytest.mark.parametrize("ending", [".docx", ".pdf", ".md"])
def test_export_from_the_window(window, monkeypatch, tmp_path, ending):
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "out"), ""))
    dialog = ExportDialog(window.standard, window)
    dialog.format.setCurrentIndex([".docx", ".pdf", ".md"].index(ending))
    assert dialog.ending() == ending
    assert dialog.options() == ExportOptions()
    window.export_as(dialog.ending(), dialog.options())
    assert (tmp_path / f"out{ending}").stat().st_size > 100
    assert shown[0].startswith("3 articles")


def test_self_test_of_the_installers(qtbot, tmp_path):
    assert run_self_test(tmp_path) == 0
    assert (tmp_path / "result.txt").read_text(encoding="utf-8") == "OK\n"
    assert (tmp_path / "window.png").stat().st_size > 1000


def test_about(window):
    text = " ".join(label.text() for label in AboutDialog(window).findChildren(QLabel))
    assert f"normia {normia_version()}" in text
    assert normia_version()[0].isdigit()


def test_user_manual(window):
    window.manual_action.trigger()
    manual = window.manual
    assert manual.isVisible()
    headings = manual.headings()
    assert headings[0] == "1. Words used in normia" and len(headings) > 20
    window.manual_action.trigger()
    assert window.manual is manual  # one window, brought to the front
    manual.search.setText("Put into the text")
    assert manual.find_next()
    manual.search.setText("no such words in the manual")
    assert not manual.find_next()


def test_the_manual_names_what_the_window_has(window):
    """Every picture exists, and every menu the manual quotes is in the window."""
    text = manual_path().read_text(encoding="utf-8")
    folder = manual_path().parent
    pictures = re.findall(r"!\[[^]]*\]\(([\w.]+\.png)\)", text)
    assert pictures and all((folder / name).is_file() for name in pictures)
    unused = {p.name for p in folder.glob("*.png")} - set(pictures)
    assert not unused
    menus = {pair for a in window.menuBar().actions() for pair in _all_actions(a.menu())}
    for top, item in re.findall(r"\*\*([A-Z][\w ]+) › ([^*]+?)\*\*", text):
        if top in ("System Settings",):
            continue
        path = item.split(" › ")
        assert (top if len(path) == 1 else path[-2], path[-1]) in menus, (top, item)


def _all_actions(menu):
    """(title of the menu, text of the item), also in submenus."""
    for item in menu.actions():
        if item.menu():
            yield from _all_actions(item.menu())
        else:
            yield menu.title().replace("&", ""), item.text().replace("&", "")


def test_sources_of_the_document(window, tmp_path, monkeypatch):
    monkeypatch.setattr(MainWindow, "_ask_changes", lambda _: Changes.ACCEPTED)
    make_draft(tmp_path / "draft.docx")
    window.import_draft_from(tmp_path / "draft.docx")
    window.centre.setCurrentWidget(window.history)
    assert window.history.source.text().startswith("draft.docx (Word draft")
    dialog = SourcesDialog(window.standard, str(tmp_path))
    assert dialog.list.topLevelItem(0).text(1) == "draft.docx"
    assert "Fingerprint (SHA-256): " + fingerprint(tmp_path / "draft.docx") in (
        dialog.details.toPlainText()
    )
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    (folder / "renamed.docx").write_bytes((tmp_path / "draft.docx").read_bytes())
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    assert dialog.find(folder) == [folder / "renamed.docx"]


def test_a_document_without_sources(window):
    dialog = SourcesDialog(window.standard, "")
    assert dialog.list.topLevelItem(0).text(1) == "not recorded"
    assert not dialog.find_button.isEnabled()
    assert "Import it again" in dialog.details.toPlainText()
