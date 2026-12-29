"""Take the pictures of the user manual from the invented example.

    uv run python tools/manual_pictures.py

Run it again whenever the window changes. It needs no display and does not touch the settings of
this computer. Only invented documents may appear in the pictures, never a real standard.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "src" / "normia" / "manual"
EXAMPLE = ROOT / "examples" / "garden_sheds.json"


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="normia-manual-"))
    os.environ["NORMIA_CONFIG_DIR"] = str(work / "settings")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT / "tests"))

    from PySide6.QtWidgets import QApplication
    from word_files import make_comments, make_draft

    from normia.core import outline
    from normia.gui.export_dialog import ExportDialog
    from normia.gui.import_dialog import ImportDialog
    from normia.gui.main_window import MainWindow
    from normia.gui.observations import ProposalDialog
    from normia.gui.sources import SourcesDialog
    from normia.gui.theme import apply_theme

    app = QApplication([])
    apply_theme("light")

    def settle() -> None:
        for _ in range(10):
            app.processEvents()

    def save(widget, name: str) -> None:
        settle()
        widget.grab().save(str(FOLDER / f"{name}.png"))
        print("written", name)

    window = MainWindow()
    window.resize(1360, 800)
    window.show()
    save(window, "start")

    window.open_path(EXAMPLE)
    window._usual_widths()

    def select(quoted: str) -> None:
        entry = next(e for e in outline.walk(window.standard) if outline.reference(e) == quoted)
        window.tree.select(entry.node.id)
        settle()

    select("2.1(2)")
    window.centre.setCurrentWidget(window.editor)
    window.side.setCurrentWidget(window.comments)
    window.comments.list.setCurrentItem(window.comments.list.topLevelItem(0))
    save(window, "window")

    window.centre.setCurrentWidget(window.overview)
    select("XX 1000-1")
    save(window.centre, "overview")

    select("2")
    window.centre.setCurrentWidget(window.preview)
    save(window.centre, "preview")

    select("XX 1000-1")
    window.side.setCurrentWidget(window.comments)
    window.comments.list.setCurrentItem(window.comments.list.topLevelItem(0))
    save(window.side, "comments")

    window.side.setCurrentWidget(window.observations)
    window.observations.list.setCurrentItem(window.observations.list.topLevelItem(0))
    save(window.side, "observations")

    window.centre.setCurrentWidget(window.history)
    save(window.centre, "versions")

    select("2.1(2)")
    window.side.setCurrentWidget(window.versions)
    save(window.side, "earlier_drafts")

    window.side.setCurrentWidget(window.annexes)
    save(window.side, "national")
    window.centre.setCurrentWidget(window.choices)
    save(window.centre, "national_choices")

    observation = next(o for o in window.standard.observations if o.proposal)
    entry = outline.find(window.standard, observation.targets[0])
    proposal = ProposalDialog(
        entry.node, observation, outline.reference(entry), window.standard.pictures, window
    )
    proposal.resize(900, 420)
    proposal.show()
    save(proposal, "proposal")
    proposal.close()

    sources = SourcesDialog(window.standard, str(work), window)
    sources.resize(900, 440)
    sources.list.setCurrentItem(sources.list.topLevelItem(2))
    sources.show()
    save(sources, "sources")
    sources.close()

    export = ExportDialog(window.standard, window)
    export.show()
    save(export, "export")
    export.close()

    draft, table = work / "Draft_of_the_shed_standard.docx", work / "Comments_on_the_draft.docx"
    make_draft(draft)
    make_comments(table)
    dialog = ImportDialog(work, window)
    dialog.add([draft, table])
    dialog.resize(900, 360)
    dialog.show()
    save(dialog, "import")
    dialog.close()

    window.setWindowModified(False)
    window.close()


if __name__ == "__main__":
    main()
