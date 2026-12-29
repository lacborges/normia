"""Main window: tree on the left, editor on the right, JSON files."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolButton,
    QWidget,
)

from normia.core import comments, outline, storage
from normia.core.annexes import (
    OtherStandard,
    accept_returned,
    add_annex,
    compare_returned,
    copy_for_country,
    find_open_points,
)
from normia.core.baselines import (
    Comparison,
    add_earlier_draft,
    add_newer_version,
    as_standard,
    baseline_of,
    changes,
    save_version,
)
from normia.core.checks import check_numbering
from normia.core.comments import View
from normia.core.drafting import apply_all, ready_to_apply
from normia.core.exports import ExportOptions, write_markdown, write_word
from normia.core.importing.batch import WordSource, import_all
from normia.core.importing.comments import find_places, read_comments
from normia.core.importing.draft import CHECK_TAG, ImportedDraft, Remark, import_draft
from normia.core.importing.pictures import convert_picture
from normia.core.importing.word import Changes, ImportFailed, count_changes, open_word
from normia.core.models import (
    Article,
    Comment,
    CommentRound,
    Decision,
    NationalAnnex,
    Purpose,
    Section,
    Standard,
)
from normia.core.observations import count_active, from_comment, observation_of
from normia.core.overview import Task
from normia.core.pdf import write_pdf
from normia.core.pictures import PictureError, add_picture, picture_link
from normia.core.reports import (
    write_annex,
    write_changes,
    write_list,
    write_overview,
    write_version_changes,
)
from normia.core.settings import load_settings, save_settings
from normia.core.undo import UndoHistory
from normia.gui.about import AboutDialog
from normia.gui.annexes import AnnexDialog, AnnexesPanel, ChoicesTable
from normia.gui.comments import CommentsPanel
from normia.gui.editor import Editor
from normia.gui.export_dialog import ExportDialog
from normia.gui.history import HistoryPanel
from normia.gui.import_dialog import ImportDialog
from normia.gui.layout import allow_narrow
from normia.gui.manual import ManualWindow
from normia.gui.observations import ObservationsPanel, today
from normia.gui.overview import OverviewPanel
from normia.gui.report import ImportReport
from normia.gui.richtext import Preview, picture_png
from normia.gui.sources import SourcesDialog
from normia.gui.start import StartPage
from normia.gui.theme import apply_theme, icon
from normia.gui.tree import StandardTree
from normia.gui.versions import VersionsPanel

FILE_FILTER = "normia documents (*.json)"
WORD_FILTER = "Word documents (*.docx)"
TABLE_FILTER = "Comment tables (*.docx *.pdf)"
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff *.wmf *.emf)"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.standard = Standard()
        self.path: Path | None = None
        self._entry: outline.Entry | None = None
        self._travelling = False

        self.tree = StandardTree()
        self.editor = Editor()
        self.comments = CommentsPanel()
        self.versions = VersionsPanel()
        self.observations = ObservationsPanel()
        self.side = QTabWidget()
        self.side.addTab(self.comments, "Comments")
        self.side.addTab(self.versions, "Earlier drafts")
        self.side.addTab(self.observations, "Observations")
        self.annexes = AnnexesPanel()
        self.side.addTab(self.annexes, "National")
        splitter = QSplitter(Qt.Orientation.Horizontal, childrenCollapsible=False)
        splitter.addWidget(self.tree)
        self.preview = Preview()
        self.centre = QTabWidget()
        self.overview = OverviewPanel()
        self.centre.addTab(self.overview, "Overview")
        self.centre.addTab(self.editor, "Edit")
        self.centre.addTab(self.preview, "Preview")
        self.history = HistoryPanel()
        self.centre.addTab(self.history, "Versions")
        self.choices = ChoicesTable()
        self.centre.addTab(self.choices, "National choices")
        splitter.addWidget(self.centre)
        splitter.addWidget(self.side)
        splitter.setStretchFactor(1, 1)
        splitter.setHandleWidth(7)
        for tabs in (self.centre, self.side):
            allow_narrow(tabs)
            tabs.setMinimumWidth(240)
        self.tree.setMinimumWidth(220)
        splitter.setSizes([360, 540, 500])
        self.splitter = splitter
        self.start = StartPage()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.start)
        self.pages.addWidget(splitter)
        self.setCentralWidget(self.pages)
        self.resize(1400, 800)
        self.setAcceptDrops(True)
        self.settings = load_settings()
        self._restore_layout()
        self.report: ImportReport | None = None
        self.manual: ManualWindow | None = None

        self.issues_button = QToolButton(
            autoRaise=True, popupMode=QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.issues_button.setMenu(QMenu(self.issues_button))
        self.statusBar().addPermanentWidget(self.issues_button)
        # Checking the whole document at every keystroke would slow typing down.
        self._check_timer = QTimer(self, singleShot=True, interval=400)
        self._check_timer.timeout.connect(self.check)

        # Typing is remembered as one step when there is a short pause.
        self._undo = UndoHistory(self.standard)
        self._undo_timer = QTimer(self, singleShot=True, interval=700)
        self._undo_timer.timeout.connect(self._remember)
        self._visited: list = []
        self._ahead: list = []

        self._create_actions()
        self.start.new_requested.connect(self.new_document)
        self.start.open_requested.connect(self.open_document)
        self.start.import_requested.connect(self.import_files)
        self.start.file_requested.connect(self._open_recent)
        self.overview.task_requested.connect(self._do_task)
        self.overview.node_requested.connect(self._select_if_present)
        self.tree.selected.connect(self._node_selected)
        self.editor.edited.connect(self._node_edited)
        self.comments.edited.connect(self._comments_edited)
        self.comments.node_requested.connect(self._select_if_present)
        self.versions.edited.connect(self._comments_edited)
        self.comments.follow_up_requested.connect(self._follow_up)
        self.observations.node_requested.connect(self._select_if_present)
        self.observations.edited.connect(self._observations_edited)
        self.observations.text_changed.connect(self._text_replaced)
        self.observations.new_step.connect(self._remember)
        self.history.node_requested.connect(self._select_if_present)
        self.history.edited.connect(self._mark_modified)
        self.history.save_requested.connect(self.save_version)
        self.history.report_requested.connect(self._report_version)
        self.annexes.node_requested.connect(self._select_if_present)
        self.annexes.country_requested.connect(self.add_country)
        self.annexes.edited.connect(self._annexes_edited)
        self.choices.chosen.connect(self._show_choice)
        self._show_document(Standard(), None)
        self.show_start()

    def _create_actions(self) -> None:
        def action(text, slot, shortcut=None) -> QAction:
            created = QAction(text, self)
            created.triggered.connect(lambda: slot())
            if shortcut:
                created.setShortcut(QKeySequence(shortcut))
            return created

        keys = QKeySequence.StandardKey
        self.new_action = action("&New", self.new_document, keys.New)
        self.open_action = action("&Open…", self.open_document, keys.Open)
        self.save_action = action("&Save", self.save_document, keys.Save)
        self.save_as_action = action("Save &as…", self.save_document_as, "Ctrl+Shift+S")
        self.import_draft_action = action("&Draft from Word…", self.import_draft)
        self.export_action = action("&Export…", self.export, "Ctrl+E")
        self.apply_action = action("Put all &settled proposals into the text", self.apply_proposals)
        self.import_newer_action = action("&Newer version from Word…", self.import_newer)
        self.save_version_action = action("Save as a &version…", self.save_version)
        self.import_earlier_action = action("&Earlier draft from Word…", self.import_earlier)
        self.sources_action = action("Sources of this &document…", self.show_sources)
        self.import_comments_action = action(
            "&Comment table from Word or PDF…", self.import_comments
        )
        self.quit_action = action("&Quit", self.close, "Ctrl+Q")
        self.add_article_action = action("Add &article", self.add_article, "Ctrl+Return")
        self.add_section_action = action("Add &section", self.add_section, "Ctrl+Shift+Return")
        self.add_subsection_action = action("Add s&ubsection", self.add_subsection)
        self.picture_action = action("Insert &picture…", self.insert_picture)
        self.add_observation_action = action(
            "New &observation", self.add_observation, "Ctrl+Shift+O"
        )
        self.up_action = action("Move &up", lambda: self.move_node(-1), "Alt+Up")
        self.down_action = action("Move &down", lambda: self.move_node(1), "Alt+Down")
        self.delete_action = action("De&lete…", self.delete_node, "Ctrl+Delete")
        self.find_action = action("&Find", self._focus_search, keys.Find)

        file_menu = self.menuBar().addMenu("&File")
        self.start_action = action("S&tart page", self.show_start)
        self.import_files_action = action("&Several files in one step…", self.import_files)
        self.undo_action = action("&Undo", self.undo, keys.Undo)
        self.redo_action = action("&Redo", self.redo, keys.Redo)
        self.back_action = action("&Back", lambda: self._travel(-1), "Alt+Left")
        self.forward_action = action("&Forward", lambda: self._travel(1), "Alt+Right")
        file_menu.addActions([self.start_action, self.new_action, self.open_action])
        self.recent_menu = file_menu.addMenu("Open &recent")
        file_menu.addSeparator()
        file_menu.addActions([self.save_action, self.save_as_action, self.save_version_action])
        file_menu.addSeparator()
        import_menu = file_menu.addMenu("&Import")
        import_menu.addActions(
            [
                self.import_files_action,
                self.import_draft_action,
                self.import_newer_action,
                self.import_earlier_action,
                self.import_comments_action,
            ]
        )
        file_menu.addAction(self.sources_action)
        file_menu.addSeparator()
        file_menu.addAction(self.export_action)
        file_menu.addSeparator()
        file_menu.addAction(self.quit_action)
        structure = [self.add_article_action, self.add_section_action, self.add_subsection_action]
        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addActions([self.undo_action, self.redo_action])
        edit_menu.addSeparator()
        edit_menu.addActions(structure)
        edit_menu.addSeparator()
        edit_menu.addActions([self.picture_action, self.add_observation_action, self.apply_action])
        edit_menu.addSeparator()
        edit_menu.addActions([self.up_action, self.down_action, self.delete_action])
        edit_menu.addSeparator()
        edit_menu.addActions([self.find_action, self.back_action, self.forward_action])
        view_menu = self.menuBar().addMenu("&View")
        self.side_action = action("&Comments and follow-up beside the text", self._show_side, "F9")
        self.side_action.setCheckable(True)
        self.side_action.setChecked(True)
        view_menu.addAction(self.side_action)
        view_menu.addAction(action("&Usual widths of the columns", self._usual_widths))
        view_menu.addSeparator()
        themes = QActionGroup(self)
        for name, value in (("As the &system", "system"), ("&Light", "light"), ("&Dark", "dark")):
            theme = action(name, lambda v=value: self.set_theme(v))
            theme.setCheckable(True)
            theme.setChecked(self.settings.theme == value)
            themes.addAction(theme)
            view_menu.addAction(theme)
        report_menu = self.menuBar().addMenu("&Reports")
        for text, title, name, writer, purpose in (
            ("&Corrigendum draft…", "Corrigendum draft", "corrigendum", write_changes,
             Purpose.CORRIGENDUM),
            ("&Amendment draft…", "Amendment draft", "amendment", write_changes,
             Purpose.AMENDMENT),
            ("Points for the &3rd generation…", "3rd generation", "3rd_generation", write_list,
             Purpose.THIRD_GENERATION),
            ("Points for the &national annexes…", "National annexes", "national_annexes",
             write_list, Purpose.NATIONAL_ANNEX),
            ("All &open observations…", "Open observations", "observations", write_list, None),
        ):  # fmt: skip
            report_menu.addAction(
                action(
                    text,
                    lambda t=title, n=name, w=writer, p=purpose: self.write_report(
                        t, n, lambda *rest: w(self.standard, p, *rest)
                    ),
                )
            )
        annex_menu = self.menuBar().addMenu("&National annexes")
        for text, slot in (
            ("&Add a country…", self.add_country),
            ("&Name and introduction…", self.edit_country),
            ("&Remove a country…", self.remove_country),
            ("&Find the places open to national choice", self.find_open_points),
            (None, None),
            ("&Send an annex to its country…", self.send_annex),
            ("Take a &returned annex…", self.take_annex),
            (None, None),
            ("Annex in &Word…", self.report_annex),
            ("&Overview of the countries in Word…", self.report_overview),
        ):
            if text:
                annex_menu.addAction(action(text, slot))
            else:
                annex_menu.addSeparator()
        help_menu = self.menuBar().addMenu("&Help")
        self.manual_action = action("&User manual", self.show_manual, keys.HelpContents)
        help_menu.addAction(self.manual_action)
        help_menu.addAction(action("&About normia", lambda: AboutDialog(self).exec()))
        self.tree.view.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        self.tree.view.addActions(
            [*structure, self.up_action, self.down_action, self.delete_action]
        )

        toolbar = self.addToolBar("Main")
        toolbar.setObjectName("main-toolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.addActions([self.open_action, self.import_files_action, self.save_action])
        toolbar.addSeparator()
        toolbar.addActions(
            [self.undo_action, self.redo_action, self.back_action, self.forward_action]
        )
        for quiet in (self.undo_action, self.redo_action, self.back_action, self.forward_action):
            button = toolbar.widgetForAction(quiet)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.addSeparator()
        toolbar.addActions(structure)
        toolbar.addSeparator()
        toolbar.addAction(self.add_observation_action)

        self.import_files_action.setIconText("Import")
        self._set_icons()

    def _set_icons(self) -> None:
        for action, name in (
            (self.new_action, "new"),
            (self.open_action, "open"),
            (self.import_files_action, "import"),
            (self.save_action, "save"),
            (self.undo_action, "undo"),
            (self.redo_action, "redo"),
            (self.back_action, "back"),
            (self.forward_action, "forward"),
            (self.add_article_action, "article"),
            (self.add_section_action, "section"),
            (self.add_subsection_action, "subsection"),
            (self.add_observation_action, "observation"),
            (self.picture_action, "picture"),
        ):
            action.setIcon(icon(name))
        for tabs, names in (
            (self.centre, ("overview", "edit", "preview", "versions", "country")),
            (self.side, ("comment", "versions", "observation", "country")),
        ):
            for position, name in enumerate(names):
                tabs.setTabIcon(position, icon(name))
        self.start.refresh_icons()

    # --- start page, theme and layout ----------------------------------------------------

    def show_start(self) -> None:
        self.start.show_recent(self.settings.recent)
        self.pages.setCurrentWidget(self.start)

    def show_sources(self) -> None:
        SourcesDialog(self.standard, self._folder(), self).exec()

    def show_manual(self) -> None:
        if self.manual is None:
            self.manual = ManualWindow(self)
        self.manual.show()
        self.manual.raise_()
        self.manual.activateWindow()

    def set_theme(self, theme: str) -> None:
        self.settings.theme = theme
        save_settings(self.settings)
        apply_theme(theme)
        self._set_icons()
        self._show_comments()
        for panel in (self.preview, self.versions):
            if panel.isVisible():
                panel.refresh()

    def _show_side(self) -> None:
        self.side.setVisible(self.side_action.isChecked() and bool(self.standard.sections))

    def _open_side(self, panel: QWidget) -> None:
        self.side_action.setChecked(True)
        self._show_side()
        self.side.setCurrentWidget(panel)

    def _usual_widths(self) -> None:
        width = sum(self.splitter.sizes())
        self.splitter.setSizes([width * part // 100 for part in (27, 40, 33)])

    def _restore_layout(self) -> None:
        if self.settings.geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.geometry.encode()))
        if len(self.settings.columns) == self.splitter.count():
            self.splitter.setSizes(self.settings.columns)

    def _save_layout(self) -> None:
        self.settings.geometry = self.saveGeometry().toBase64().data().decode()
        if self.pages.currentWidget() is self.splitter and self.side.isVisible():
            self.settings.columns = self.splitter.sizes()
        save_settings(self.settings)

    def _used(self, path: Path) -> None:
        self.settings.add_recent(path)
        save_settings(self.settings)
        self._fill_recent_menu()

    def _fill_recent_menu(self) -> None:
        self.recent_menu.clear()
        for name in self.settings.recent:
            path = Path(name)
            if path.is_file():
                self.recent_menu.addAction(path.name, lambda p=path: self._open_recent(p))
        self.recent_menu.setEnabled(not self.recent_menu.isEmpty())

    def _open_recent(self, path: Path) -> None:
        if self._may_leave_document():
            self.open_path(path)

    def dragEnterEvent(self, event) -> None:
        if self._dropped(event):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = self._dropped(event)
        event.acceptProposedAction()
        # The dialog must not open inside the drop, or the file manager would wait for it.
        QTimer.singleShot(0, lambda: self.open_dropped(paths))

    @staticmethod
    def _dropped(event) -> list[Path]:
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        return [p for p in paths if p.suffix.casefold() in (".docx", ".pdf", ".json")]

    def open_dropped(self, paths: list[Path]) -> None:
        words = [path for path in paths if path.suffix.casefold() in (".docx", ".pdf")]
        if words:
            self.import_files(words)
        elif paths:
            self._open_recent(paths[0])

    # --- undo ----------------------------------------------------------------------------

    def setWindowModified(self, modified: bool) -> None:
        """Every change goes through here, so this is where undo notices it."""
        super().setWindowModified(modified)
        if modified:
            self._undo_timer.start()
            self.undo_action.setEnabled(True)

    def _remember(self) -> None:
        self._undo_timer.stop()
        self._undo.remember(self.standard)
        self._update_undo()

    def _update_undo(self) -> None:
        self.undo_action.setEnabled(self._undo.can_undo)
        self.redo_action.setEnabled(self._undo.can_redo)

    def undo(self) -> None:
        self._remember()
        if self._undo.can_undo:
            self._replace(self._undo.undo(self.standard))

    def redo(self) -> None:
        self._remember()
        if self._undo.can_redo:
            self._replace(self._undo.redo(self.standard))

    def _replace(self, standard: Standard) -> None:
        """Show another state of the same document, at the same place if it exists."""
        selected = self.tree.selected_id()
        self.standard = standard
        ids = {entry.node.id for entry in outline.walk(standard)}
        self.tree.show_standard(standard, selected if selected in ids else standard.id)
        self._show_comments()
        self.check()
        super().setWindowModified(not self._undo.is_saved or self.path is None)
        self._undo_timer.stop()
        self._update_undo()

    # --- going back ----------------------------------------------------------------------

    def _travel(self, direction: int) -> None:
        source, target = (
            (self._visited, self._ahead) if direction < 0 else (self._ahead, self._visited)
        )
        ids = {entry.node.id for entry in outline.walk(self.standard)}
        while source:
            node_id = source.pop()
            if node_id in ids:
                target.append(self._entry.node.id if self._entry else self.standard.id)
                self._travelling = True
                self.tree.select(node_id)
                self._travelling = False
                break
        self._update_travel()

    def _update_travel(self) -> None:
        self.back_action.setEnabled(bool(self._visited))
        self.forward_action.setEnabled(bool(self._ahead))

    # --- overview ------------------------------------------------------------------------

    def _do_task(self, task: Task) -> None:
        """Go to the place in the window where the task can be done."""
        views = {
            Task.PLACES: View.PLACE_TO_CHECK,
            Task.DECISIONS: View.DECISION_TO_CHECK,
            Task.OPEN_COMMENTS: View.OPEN,
            Task.NO_EFFECT: View.NO_EFFECT,
        }
        if task is Task.IMPORT:
            self.tree.search.setText(CHECK_TAG)
            self.centre.setCurrentWidget(self.preview)
        elif task is Task.NUMBERING:
            self.tree.select(check_numbering(self.standard)[0].node_id)
            self.centre.setCurrentWidget(self.editor)
        elif task in views:
            self.tree.select(self.standard.id)
            self._open_side(self.comments)
            self.comments.view.setCurrentText(views[task].value)
            self.centre.setCurrentWidget(self.preview)
        elif task is Task.TO_APPLY:
            self.apply_proposals()
        elif task in (Task.OBSERVATIONS, Task.PROPOSALS):
            self.tree.select(self.standard.id)
            self._open_side(self.observations)
            self.observations.view.setCurrentIndex(1)
        else:
            self._open_side(self.annexes)
            self.centre.setCurrentWidget(self.choices)

    # --- files ---------------------------------------------------------------------------

    def new_document(self) -> None:
        if self._may_leave_document():
            self._show_document(Standard(), None)

    def open_document(self) -> None:
        if not self._may_leave_document():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Open", self._folder(), FILE_FILTER)
        if name:
            self.open_path(Path(name))

    def open_path(self, path: Path) -> bool:
        try:
            loaded = storage.load(path)
        except (OSError, storage.FormatError) as error:
            QMessageBox.critical(self, "Cannot open the file", f"{path}\n\n{error}")
            return False
        self._show_document(loaded.standard, path)
        self._used(path)
        if loaded.standard.comment_rounds or loaded.standard.baselines:
            self.centre.setCurrentWidget(self.overview)
        if loaded.upgraded_from is not None:
            self.setWindowModified(True)
            self.statusBar().showMessage(
                f"Upgraded from format version {loaded.upgraded_from}. Save to keep the upgrade."
            )
        return True

    def save_document(self) -> bool:
        return self._save_to(self.path) if self.path else self.save_document_as()

    def save_document_as(self) -> bool:
        dialog = QFileDialog(self, "Save as", self._folder(), FILE_FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.selectFile(self.path.name if self.path else self._suggested_name())
        if not dialog.exec():
            return False
        return self._save_to(Path(dialog.selectedFiles()[0]))

    def _save_to(self, path: Path) -> bool:
        try:
            storage.save(self.standard, path)
        except OSError as error:
            QMessageBox.critical(self, "Cannot save the file", f"{path}\n\n{error}")
            return False
        self.path = path
        self._remember()
        self._undo.mark_saved()
        self.setWindowModified(False)
        self._used(path)
        self._update_title()
        self.statusBar().showMessage(f"Saved {path}", 5000)
        return True

    def _folder(self) -> str:
        return str(self.path.parent if self.path else Path.home())

    def _suggested_name(self) -> str:
        code = "".join(c if c.isalnum() or c in "-." else "_" for c in self.standard.code)
        return (code.strip("._") or "standard") + ".json"

    def _may_leave_document(self) -> bool:
        if not self.isWindowModified():
            return True
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save the changes to this document first?",
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Save,
        )
        if answer == buttons.Save:
            return self.save_document()
        return answer == buttons.Discard

    def closeEvent(self, event: QCloseEvent) -> None:
        event.setAccepted(self._may_leave_document())
        if event.isAccepted():
            self._save_layout()

    # --- imports -------------------------------------------------------------------------

    def import_files(self, paths: list[Path] | None = None) -> None:
        """The guided import of drafts and comment tables."""
        if not self._may_leave_document():
            return
        dialog = ImportDialog(self._folder(), self)
        if paths:
            dialog.add(paths)
        if dialog.exec():
            self.import_sources(dialog.sources)

    def import_sources(self, sources: list[WordSource]) -> None:
        try:
            with self._busy():
                result = import_all(sources)
        except (OSError, ImportFailed) as error:
            QMessageBox.critical(self, "Cannot import the files", str(error))
            return
        self._show_document(result.standard, None)
        self.setWindowModified(True)
        self.centre.setCurrentWidget(self.overview)
        remarks = [Remark(None, message) for message in result.messages] + result.remarks
        text = (
            f"{len(sources)} files were imported. The first lines say what was done with each "
            "file. The others are points of the current text to compare with the source: click "
            "one to go there."
        )
        self._show_report("the files", remarks, text)

    def import_draft(self) -> None:
        if not self._may_leave_document():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Import a draft", self._folder(), WORD_FILTER)
        if name:
            self.import_draft_from(Path(name))

    def import_draft_from(self, path: Path) -> None:
        result = self._read_draft(path)
        if result is None:
            return
        result.standard.version = path.stem
        result.standard.version_date = result.saved
        self._show_document(result.standard, None)
        self.setWindowModified(True)
        self._show_report(path.name, result.remarks)

    def _read_draft(self, path: Path) -> ImportedDraft | None:
        try:
            changes = Changes.ACCEPTED
            if count_changes(open_word(path)):
                changes = self._ask_changes()
                if changes is None:
                    return None
            with self._busy():
                return import_draft(path, changes)
        except (OSError, ImportFailed) as error:
            QMessageBox.critical(self, "Cannot import the draft", f"{path}\n\n{error}")
            return None

    def import_earlier(self) -> None:
        if not self.standard.sections:
            QMessageBox.information(
                self, "Import an earlier draft", "First open or import the most recent draft."
            )
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Import an earlier draft", self._folder(), WORD_FILTER
        )
        if name:
            self.import_earlier_from(Path(name))

    def import_earlier_from(self, path: Path) -> None:
        result = self._read_draft(path)
        if result is None:
            return
        if not result.standard.sections:
            QMessageBox.critical(self, "Cannot import the draft", f"No headings found in {path}")
            return
        title, confirmed = QInputDialog.getText(
            self, "Earlier draft", "Name of this draft:", text=path.stem
        )
        if not confirmed:
            return
        title = title.strip() or path.stem
        if any(existing.title == title for existing in self.standard.baselines):
            QMessageBox.information(self, "Earlier draft", f"{title} is already here.")
            return
        with self._busy():
            found = add_earlier_draft(self.standard, result.standard, title, result.saved)
        self._comments_edited()
        self._show_comparison(found)

    def _show_comparison(self, found: Comparison) -> None:
        doubtful = [match for match in found.matches if not match.is_certain]
        remarks = [
            Remark(m.node_id, f"{m.old} was recognised in {m.new} ({m.similarity:.0%} alike)")
            for m in sorted(doubtful, key=lambda m: m.similarity)
        ]
        remarks += [Remark(None, f"{old} was not found later") for old in found.without_match]
        text = (
            f"{len(found.matches)} paragraphs of this draft were recognised in later texts. "
            f"{len(doubtful)} of them changed a lot and should be checked: click one, and compare "
            "the texts in “Earlier drafts”."
        )
        self._open_side(self.versions)
        self._show_report(found.baseline.title, remarks, text)

    def _ask_changes(self) -> Changes | None:
        box = QMessageBox(self)
        box.setWindowTitle("Tracked changes")
        box.setText("This draft contains tracked changes. Which text do you want to import?")
        box.setInformativeText(
            "Comments usually refer to the text as it was sent, which can be the one before the "
            "changes."
        )
        role = QMessageBox.ButtonRole.AcceptRole
        before = box.addButton("Before the changes", role)
        after = box.addButton("With the changes", role)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return {before: Changes.ORIGINAL, after: Changes.ACCEPTED}.get(box.clickedButton())

    def import_comments(self) -> None:
        if not self.standard.sections:
            QMessageBox.information(
                self, "Import comments", "First open or import the draft that was commented on."
            )
            return
        name, _ = QFileDialog.getOpenFileName(self, "Import comments", self._folder(), TABLE_FILTER)
        if name:
            self.import_comments_from(Path(name))

    def import_comments_from(self, path: Path) -> None:
        try:
            with self._busy():
                added = read_comments(path)
        except (OSError, ImportFailed) as error:
            QMessageBox.critical(self, "Cannot import the comments", f"{path}\n\n{error}")
            return
        same = comments.find_same_round(self.standard, added)
        if same is not None:
            self._update_round(same, added)
            return
        if not self._choose_draft(added):
            return
        shift = find_places(added, self._draft_of(added))
        comments.add_round(self.standard, added)
        self._open_side(self.comments)
        self.tree.select(self.standard.id)
        self._comments_edited()
        total = len(added.comments)
        exact = sum(comment.place_is_certain for comment in added.comments)
        unclear = sum(c.decision is Decision.TO_CHECK for c in added.comments)
        note = ""
        if shift:
            note = (
                "\n\nThe comments use clause numbers one higher than this draft (4.2 for 4.1). "
                "This was taken into account."
            )
        QMessageBox.information(
            self,
            "Comments imported",
            f"{total} comments were imported.\n\n"
            f"Placed exactly: {exact}\n"
            f"Place to check: {total - exact}\n"
            f"Decision to check: {unclear}{note}",
        )

    def _draft_of(self, group: CommentRound) -> Standard:
        return as_standard(self.standard, baseline_of(self.standard, group))

    def _choose_draft(self, added: CommentRound) -> bool:
        """Ask which draft the comments are about. The best one is proposed."""
        if not self.standard.baselines:
            return True
        found = comments.suggest_draft(self.standard, added)
        names = [
            f"{baseline.title if baseline else 'Current text'}  ({count} quoted passages found)"
            for baseline, count in found
        ]
        name, confirmed = QInputDialog.getItem(
            self, "Import comments", "Which draft are these comments about?", names, 0, False
        )
        if confirmed:
            baseline = found[names.index(name)][0]
            added.baseline_id = baseline.id if baseline else None
        return confirmed

    def _update_round(self, same: CommentRound, copy: CommentRound) -> None:
        title = same.title
        update = comments.update_round(self.standard, same, copy)
        if update.added:
            extra = CommentRound(baseline_id=same.baseline_id, comments=update.added)
            find_places(extra, self._draft_of(same))
        self._comments_edited()
        kept = "The earlier decisions are kept in the history."
        if update.is_older:
            kept = "This copy is older, so its decisions were added to the history only."
        QMessageBox.information(
            self,
            "Comments updated",
            f"This is another copy of “{title}”.\n\n"
            f"Different decisions or observations: {len(update.changed)}\n"
            f"New comments: {len(update.added)}\n\n{kept}",
        )

    def _show_report(self, name: str, remarks: list[Remark], text: str = "") -> None:
        if self.report is not None:
            self.report.close()
        self.report = ImportReport(name, remarks, self, text)
        self.report.node_requested.connect(self._select_if_present)
        self.report.show()

    def _select_if_present(self, node_id) -> None:
        if any(entry.node.id == node_id for entry in outline.walk(self.standard)):
            self.tree.select(node_id)

    @contextmanager
    def _busy(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()

    # --- structure -----------------------------------------------------------------------

    def _current_section(self) -> Section | None:
        if self._entry is None:
            return None
        node = self._entry.node
        return (
            self._entry.parent
            if isinstance(node, Article)
            else (node if isinstance(node, Section) else None)
        )

    def add_article(self) -> None:
        section = self._current_section()
        if section is not None:
            node = self._entry.node
            after = node if isinstance(node, Article) else None
            self._structure_changed(outline.add_article(section, after).id)

    def insert_picture(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Insert a picture", self._folder(), PICTURE_FILTER
        )
        if name:
            self.insert_picture_from(Path(name))

    def insert_picture_from(self, path: Path) -> None:
        if self._entry is None or not isinstance(self._entry.node, Article):
            return
        try:
            picture, _ = convert_picture(path.read_bytes())
        except (OSError, PictureError) as error:
            QMessageBox.critical(self, "Cannot insert the picture", f"{path}\n\n{error}")
            return
        key = add_picture(self.standard.pictures, picture)
        self.centre.setCurrentWidget(self.editor)
        self.editor.forms[Article].fields["body"].insertPlainText(picture_link(key))

    def add_section(self) -> None:
        section = self._current_section()
        parent = outline.find(self.standard, section.id).parent if section else self.standard
        self._structure_changed(outline.add_section(parent, section).id)

    def add_subsection(self) -> None:
        section = self._current_section()
        if section is not None:
            self._structure_changed(outline.add_section(section).id)

    def move_node(self, offset: int) -> None:
        if self._entry is not None and outline.can_move(self._entry, offset):
            outline.move(self._entry, offset)
            self._structure_changed(self._entry.node.id)

    def delete_node(self) -> None:
        entry = self._entry
        if entry is None or entry.parent is None:
            return
        what = outline.reference(entry) or "this item"
        inside = ""
        if isinstance(entry.node, Section):
            inside = " and everything inside it"
        answer = QMessageBox.question(self, "Delete", f"Delete {what}{inside}? You can undo it.")
        if answer == QMessageBox.StandardButton.Yes:
            outline.remove(entry)
            comments.release_lost_places(self.standard)
            self._structure_changed(entry.parent.id)

    def _structure_changed(self, select) -> None:
        self.setWindowModified(True)
        self._remember()  # each change of the structure is a step of its own
        self.tree.show_standard(self.standard, select)
        self._show_comments()
        self.check()

    # --- display -------------------------------------------------------------------------

    def _show_document(self, standard: Standard, path: Path | None) -> None:
        self.standard = standard
        self.path = path
        if self.report is not None:
            self.report.close()
            self.report = None
        self._undo = UndoHistory(standard)
        self._undo_timer.stop()
        self._entry, self._visited, self._ahead = None, [], []
        self.pages.setCurrentWidget(self.splitter)
        self.tree.show_standard(standard, standard.id, fresh=True)
        self._show_comments()
        self.setWindowModified(False)
        self._update_undo()
        self._update_travel()
        self._fill_recent_menu()
        self.statusBar().clearMessage()
        self._update_title()
        self.check()

    def _node_selected(self, node_id) -> None:
        shown = self._entry.node.id if self._entry else None
        entry = outline.find(self.standard, node_id) if node_id else None
        same = entry is not None and shown == node_id and entry.node is self._entry.node
        if entry is not None and shown not in (None, entry.node.id) and not self._travelling:
            self._visited = [*self._visited[-99:], shown]
            self._ahead.clear()
            self._update_travel()
        self._entry = entry
        if not same:  # reloading the form would lose the cursor and its undo history
            self.editor.show_entry(entry)
        self.comments.show_entry(self.standard, entry)
        self.versions.show_entry(self.standard, entry)
        self.preview.show_entry(self.standard, entry)
        self.observations.show_entry(self.standard, entry)
        self.annexes.show_entry(self.standard, entry)
        section = self._current_section()
        self.add_article_action.setEnabled(section is not None)
        self.add_subsection_action.setEnabled(section is not None)
        self.picture_action.setEnabled(entry is not None and isinstance(entry.node, Article))
        self.delete_action.setEnabled(entry is not None and entry.parent is not None)
        self.up_action.setEnabled(entry is not None and outline.can_move(entry, -1))
        self.down_action.setEnabled(entry is not None and outline.can_move(entry, 1))

    def _show_comments(self) -> None:
        self._show_side()
        self._show_counts()
        self._show_changes()
        self.comments.refresh()
        self.observations.refresh()
        self.annexes.refresh()
        self.history.show_standard(self.standard)
        self.choices.show_standard(self.standard)
        self.overview.show_standard(self.standard)

    def _show_counts(self) -> None:
        self.tree.show_counts(comments.count_comments(self.standard), count_active(self.standard))

    def _show_changes(self) -> None:
        """Mark in the tree what is different from the version before."""
        found, since = {}, ""
        if self.standard.baselines:
            before = self.standard.baselines[-1]
            since = before.title
            found = {c.node_id: c.kind.value for c in changes(self.standard, None, before)}
        self.tree.show_changes(found, since)

    def _mark_modified(self) -> None:
        self.setWindowModified(True)

    # --- versions ---

    def import_newer(self) -> None:
        if not self.standard.sections:
            self.import_draft()
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Import a newer version", self._folder(), WORD_FILTER
        )
        if name:
            self.import_newer_from(Path(name))

    def import_newer_from(self, path: Path) -> None:
        result = self._read_draft(path)
        if result is None:
            return
        if not result.standard.sections:
            QMessageBox.critical(self, "Cannot import the version", f"No headings found in {path}")
            return
        present = self.standard.version_date
        if present and result.saved and result.saved < present:
            answer = QMessageBox.question(
                self,
                "Import a newer version",
                f"This file was saved on {result.saved}, before the current version ({present}). "
                "Import it as the newer version all the same?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        previous, confirmed = QInputDialog.getText(
            self,
            "Current version",
            "The present text is kept as an earlier version. Its name:",
            text=self.standard.version or (self.path.stem if self.path else "Previous version"),
        )
        if not confirmed:
            return
        title, confirmed = QInputDialog.getText(
            self, "Newer version", "Name of the new version:", text=path.stem
        )
        if not confirmed:
            return
        with self._busy():
            found = add_newer_version(
                self.standard,
                result.standard,
                title.strip() or path.stem,
                result.saved,
                previous.strip() or "Previous version",
            )
        self.setWindowModified(True)
        self.tree.show_standard(self.standard, self.standard.id)
        self._show_comments()
        self.check()
        self.centre.setCurrentWidget(self.history)
        doubtful = [match for match in found.matches if not match.is_certain]
        remarks = [
            Remark(m.node_id, f"{m.old} was recognised as the former {m.new} ({m.similarity:.0%})")
            for m in sorted(doubtful, key=lambda m: m.similarity)
        ]
        remarks += result.remarks
        text = (
            f"{len(found.matches)} paragraphs were recognised, {len(found.without_match)} are new. "
            f"{len(doubtful)} changed a lot: click one, and compare the texts in “Earlier drafts”. "
            "The other points come from reading the file."
        )
        self._show_report(path.name, remarks, text)

    def save_version(self) -> None:
        if not self.standard.sections:
            return
        name, confirmed = QInputDialog.getText(
            self, "Save as a version", "Name of this version:", text=self.standard.version
        )
        if not confirmed or not name.strip():
            return
        note, confirmed = QInputDialog.getText(
            self,
            "Save as a version",
            "What changed, in a few words:",
            text=self.standard.version_note,
        )
        if confirmed:
            save_version(self.standard, name.strip(), note.strip(), today())
            self._comments_edited()

    def _report_version(self, version, before) -> None:
        self.write_report(
            "Changes in Word",
            "changes",
            lambda *rest: write_version_changes(self.standard, version, before, *rest),
        )

    # --- national annexes ---

    def _annexes_edited(self) -> None:
        self.setWindowModified(True)
        self.choices.show_standard(self.standard)
        self.overview.show_standard(self.standard)

    def _show_choice(self, node_id, annex: NationalAnnex) -> None:
        self._select_if_present(node_id or self.standard.id)
        self._open_side(self.annexes)
        self.annexes.choose(annex)

    def add_country(self) -> None:
        if not self.standard.sections:
            return
        new = NationalAnnex(country="", code=f"{self.standard.code}/NA".strip("/"))
        if AnnexDialog(new, self).exec():
            self.add_country_from(new)

    def add_country_from(self, details: NationalAnnex) -> None:
        if any(a.country == details.country for a in self.standard.national_annexes):
            QMessageBox.information(self, "Add a country", f"{details.country} is already here.")
            return
        annex = add_annex(self.standard, details.country)
        for name in ("code", "title", "edition", "introduction"):
            setattr(annex, name, getattr(details, name))
        self._annexes_edited()
        self._open_side(self.annexes)
        self.annexes.choose(annex)

    def _ask_annex(self, title: str) -> NationalAnnex | None:
        annexes = self.standard.national_annexes
        if not annexes:
            QMessageBox.information(self, title, "There is no national annex yet. Add a country.")
            return None
        chosen = self.annexes.annex()
        if chosen is not None or len(annexes) == 1:
            return chosen or annexes[0]
        names = [annex.country for annex in annexes]
        name, confirmed = QInputDialog.getItem(self, title, "Country:", names, 0, False)
        return annexes[names.index(name)] if confirmed else None

    def edit_country(self) -> None:
        annex = self._ask_annex("National annex")
        if annex is not None and AnnexDialog(annex, self).exec():
            self._annexes_edited()
            self.annexes.choose(annex)

    def remove_country(self) -> None:
        annex = self._ask_annex("Remove a country")
        if annex is None:
            return
        answer = QMessageBox.question(
            self,
            "Remove a country",
            f"Remove the annex of {annex.country} with {len(annex.choices)} choices? "
            "You can undo it.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            rest = [a for a in self.standard.national_annexes if a is not annex]
            self.standard.national_annexes[:] = rest
            self._annexes_edited()
            self.annexes.refresh()

    def find_open_points(self) -> None:
        count = find_open_points(self.standard)
        if count:
            self._annexes_edited()
        self.annexes.refresh()
        self.choices.show_standard(self.standard)
        QMessageBox.information(self, "National choice", f"{count} new places were marked.")

    def send_annex(self) -> None:
        annex = self._ask_annex("Send an annex")
        if annex is None:
            return
        suggested = (
            Path(self._folder()) / f"{Path(self._suggested_name()).stem}_{annex.country}.json"
        )
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Send an annex to its country", str(suggested), FILE_FILTER
        )
        if not chosen:
            return
        path = Path(chosen)
        if self.path is not None and path.resolve() == self.path.resolve():
            QMessageBox.critical(self, "Send an annex", "This would overwrite the open document.")
            return
        try:
            storage.save(copy_for_country(self.standard, annex), path)
        except OSError as error:
            QMessageBox.critical(self, "Cannot save the file", f"{path}\n\n{error}")
            return
        QMessageBox.information(
            self,
            "Send an annex",
            f"{path}\n\nThis file contains the text of the standard and the annex of "
            f"{annex.country} only. Comments, observations, rationale, earlier versions and other "
            "countries are left out.",
        )

    def take_annex(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Take a returned annex", self._folder(), FILE_FILTER
        )
        if name:
            self.take_annex_from(Path(name))

    def take_annex_from(self, path: Path) -> None:
        title = "Take a returned annex"
        try:
            other = storage.load(path).standard
            found = compare_returned(self.standard, other)
        except (OSError, storage.FormatError, OtherStandard) as error:
            QMessageBox.critical(self, title, f"{path}\n\n{error}")
            return
        if not found:
            QMessageBox.information(self, title, "There is no national annex in this file.")
        for returned in found:
            country = returned.annex.country
            if returned.present is not None and not returned.differences:
                QMessageBox.information(self, title, f"{country}: nothing is different.")
                continue
            listed = "\n".join(returned.differences[:20])
            more = len(returned.differences) - 20
            listed += f"\nand {more} more" if more > 0 else ""
            answer = QMessageBox.question(
                self,
                title,
                f"Take the annex of {country}? It replaces the one in this document.\n\n{listed}",
            )
            if answer == QMessageBox.StandardButton.Yes:
                accept_returned(self.standard, other, returned)
                self._annexes_edited()
        self.annexes.refresh()

    def report_annex(self) -> None:
        annex = self._ask_annex("Annex in Word")
        if annex is not None:
            self.write_report(
                "Annex in Word",
                f"NA_{annex.country}",
                lambda *rest: write_annex(self.standard, annex, *rest),
            )

    def report_overview(self) -> None:
        self.write_report(
            "Overview of the countries",
            "national_choices",
            lambda *rest: write_overview(self.standard, *rest),
        )

    def _observations_edited(self) -> None:
        self.setWindowModified(True)
        self._show_counts()
        self.comments.refresh()  # "Make an observation" depends on it
        self.overview.show_standard(self.standard)

    def _text_replaced(self) -> None:
        """The text of the selected article was changed outside of the editor."""
        self.editor.show_entry(self._entry)
        for entry in outline.walk(self.standard):
            self.tree.refresh(entry)
        self.check()
        self.history.show_standard(self.standard)

    def apply_proposals(self) -> None:
        count = len(ready_to_apply(self.standard))
        if not count:
            QMessageBox.information(
                self, "Proposals", "There is no settled proposal that is not in the text yet."
            )
            return
        answer = QMessageBox.question(
            self, "Proposals", f"Put {count} settled proposals into the text? You can undo it."
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._remember()
            apply_all(self.standard, today())
            self._observations_edited()
            self.observations.refresh()
            self._text_replaced()

    def export(self) -> None:
        if not self.standard.sections:
            return
        dialog = ExportDialog(self.standard, self)
        if dialog.exec():
            self.export_as(dialog.ending(), dialog.options())

    def export_as(self, ending: str, options: ExportOptions) -> None:
        country = f"_{options.annex.country}" if options.annex else ""
        stem = Path(self._suggested_name()).stem + country
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Export", str(Path(self._folder()) / f"{stem}{ending}"), f"*{ending}"
        )
        if not chosen:
            return
        path = Path(chosen)
        if path.suffix.casefold() != ending:
            path = path.with_name(path.name + ending)
        try:
            with self._busy():
                if ending == ".md":
                    count = write_markdown(self.standard, path, options)
                elif ending == ".pdf":
                    count = write_pdf(self.standard, path, options, picture_png)
                else:
                    count = write_word(self.standard, path, options, picture_png)
        except OSError as error:
            QMessageBox.critical(
                self,
                "Cannot export",
                f"{path}\n\n{error}\n\nIs the file still open in another program?",
            )
            return
        QMessageBox.information(self, "Export", f"{count} articles were written to\n{path}")

    def _follow_up(self, comment: Comment, group: CommentRound) -> None:
        observation = observation_of(self.standard, comment)
        if observation is None:
            observation = from_comment(self.standard, comment, group)
            self._observations_edited()
        self._open_side(self.observations)
        if observation.targets and self.tree.selected_id() not in observation.targets:
            self._select_if_present(observation.targets[0])
        self.observations.show_observation(observation)

    def add_observation(self) -> None:
        if self.standard.sections:
            self._open_side(self.observations)
            self.observations.add()

    def write_report(self, title: str, name: str, write) -> None:
        """``write`` gets the path, the date and a function to draw SVG pictures."""
        suggested = Path(self._folder()) / f"{Path(self._suggested_name()).stem}_{name}.docx"
        chosen, _ = QFileDialog.getSaveFileName(self, title, str(suggested), WORD_FILTER)
        if not chosen:
            return
        path = Path(chosen)
        if path.suffix.casefold() != ".docx":
            path = path.with_name(path.name + ".docx")
        try:
            with self._busy():
                count = write(path, today(), picture_png)
        except OSError as error:
            QMessageBox.critical(
                self,
                "Cannot write the report",
                f"{path}\n\n{error}\n\nIs the file still open in Word?",
            )
            return
        QMessageBox.information(self, title, f"{count} points were written to\n{path}")

    def _comments_edited(self) -> None:
        self.setWindowModified(True)
        self._show_comments()

    def _node_edited(self) -> None:
        self.setWindowModified(True)
        self.tree.refresh(self._entry)
        self.editor.refresh_heading(self._entry)
        self._check_timer.start()

    def check(self) -> None:
        """List the numbering issues in the status bar; choosing one goes to it."""
        self._check_timer.stop()
        if self.versions.isVisible():
            self.versions.refresh()
        if self.preview.isVisible():
            self.preview.refresh()
        self.observations.refresh()  # a proposal can be outdated now
        self.annexes.refresh()
        self.choices.show_standard(self.standard)
        self._show_changes()
        issues = check_numbering(self.standard)
        menu = self.issues_button.menu()
        menu.clear()
        for issue in issues[:30]:
            menu.addAction(issue.message, lambda i=issue.node_id: self.tree.select(i))
        if len(issues) > 30:
            menu.addAction(f"and {len(issues) - 30} more").setEnabled(False)
        count = len(issues)
        self.issues_button.setEnabled(count > 0)
        self.issues_button.setText(
            f"{count} numbering issue{'s' if count > 1 else ''}" if count else "Numbering OK"
        )

    def _focus_search(self) -> None:
        self.tree.search.setFocus()
        self.tree.search.selectAll()

    def _update_title(self) -> None:
        name = self.path.name if self.path else "Untitled"
        self.setWindowTitle(f"{name}[*] – normia")
