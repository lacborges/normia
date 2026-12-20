"""Main window: tree on the left, editor on the right, JSON files."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QToolButton,
)

from normia.core import outline, storage
from normia.core.checks import check_numbering
from normia.core.models import Article, Section, Standard
from normia.gui.editor import Editor
from normia.gui.tree import StandardTree

FILE_FILTER = "normia documents (*.json)"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.standard = Standard()
        self.path: Path | None = None
        self._entry: outline.Entry | None = None

        self.tree = StandardTree()
        self.editor = Editor()
        splitter = QSplitter(Qt.Orientation.Horizontal, childrenCollapsible=False)
        splitter.addWidget(self.tree)
        splitter.addWidget(self.editor)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 720])
        self.setCentralWidget(splitter)
        self.resize(1100, 720)

        self.issues_button = QToolButton(
            autoRaise=True, popupMode=QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.issues_button.setMenu(QMenu(self.issues_button))
        self.statusBar().addPermanentWidget(self.issues_button)
        # Checking the whole document at every keystroke would slow typing down.
        self._check_timer = QTimer(self, singleShot=True, interval=400)
        self._check_timer.timeout.connect(self.check)

        self._create_actions()
        self.tree.selected.connect(self._node_selected)
        self.editor.edited.connect(self._node_edited)
        self._show_document(Standard(), None)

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
        self.quit_action = action("&Quit", self.close, "Ctrl+Q")
        self.add_article_action = action("Add &article", self.add_article, "Ctrl+Return")
        self.add_section_action = action("Add &section", self.add_section, "Ctrl+Shift+Return")
        self.add_subsection_action = action("Add s&ubsection", self.add_subsection)
        self.up_action = action("Move &up", lambda: self.move_node(-1), "Alt+Up")
        self.down_action = action("Move &down", lambda: self.move_node(1), "Alt+Down")
        self.delete_action = action("De&lete…", self.delete_node, "Ctrl+Delete")
        self.find_action = action("&Find", self._focus_search, keys.Find)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addActions([self.new_action, self.open_action])
        file_menu.addSeparator()
        file_menu.addActions([self.save_action, self.save_as_action])
        file_menu.addSeparator()
        file_menu.addAction(self.quit_action)
        structure = [self.add_article_action, self.add_section_action, self.add_subsection_action]
        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addActions(structure)
        edit_menu.addSeparator()
        edit_menu.addActions([self.up_action, self.down_action, self.delete_action])
        edit_menu.addSeparator()
        edit_menu.addAction(self.find_action)
        self.tree.view.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        self.tree.view.addActions(
            [*structure, self.up_action, self.down_action, self.delete_action]
        )

        toolbar = self.addToolBar("Main")
        toolbar.setObjectName("main-toolbar")
        toolbar.setMovable(False)
        toolbar.addActions([self.open_action, self.save_action])
        toolbar.addSeparator()
        toolbar.addActions(structure)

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
        self.setWindowModified(False)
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
        answer = QMessageBox.question(
            self, "Delete", f"Delete {what}{inside}? This cannot be undone."
        )
        if answer == QMessageBox.StandardButton.Yes:
            outline.remove(entry)
            self._structure_changed(entry.parent.id)

    def _structure_changed(self, select) -> None:
        self.setWindowModified(True)
        self.tree.show_standard(self.standard, select)
        self.check()

    # --- display -------------------------------------------------------------------------

    def _show_document(self, standard: Standard, path: Path | None) -> None:
        self.standard = standard
        self.path = path
        self.tree.show_standard(standard, standard.id, fresh=True)
        self.setWindowModified(False)
        self.statusBar().clearMessage()
        self._update_title()
        self.check()

    def _node_selected(self, node_id) -> None:
        shown = self._entry.node.id if self._entry else None
        entry = outline.find(self.standard, node_id) if node_id else None
        same = entry is not None and shown == node_id and entry.node is self._entry.node
        self._entry = entry
        if not same:  # reloading the form would lose the cursor and its undo history
            self.editor.show_entry(entry)
        section = self._current_section()
        self.add_article_action.setEnabled(section is not None)
        self.add_subsection_action.setEnabled(section is not None)
        self.delete_action.setEnabled(entry is not None and entry.parent is not None)
        self.up_action.setEnabled(entry is not None and outline.can_move(entry, -1))
        self.down_action.setEnabled(entry is not None and outline.can_move(entry, 1))

    def _node_edited(self) -> None:
        self.setWindowModified(True)
        self.tree.refresh(self._entry)
        self.editor.refresh_heading(self._entry)
        self._check_timer.start()

    def check(self) -> None:
        """List the numbering issues in the status bar; choosing one goes to it."""
        self._check_timer.stop()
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
