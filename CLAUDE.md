# normia

Cross-platform desktop application (Linux, Windows, macOS) for people who draft technical
standards. First target: the 2nd generation of the Eurocodes and their national annexes.

It serves two purposes:

1. **Drafting:** edit a standard paragraph by paragraph, with its rationale and tags, and export it
   to PDF, DOCX, Markdown and JSON.
2. **Follow-up:** collect remarks, caveats, needs and comment decisions on each paragraph, to prepare
   corrigenda and amendments and to make the 3rd generation easier to write.

It works on a single JSON file, or on a committee's shared database in the cloud.
It must stay simple to use: a drafter who is not a programmer needs no training for the basics.

**Read `SPEC.md` before any feature work.** It holds the data model, the workflows, the phases and the
decisions. When a decision is made or a phase lands, update `SPEC.md` in the same change.

# Commands

```
uv sync                                    # install everything
uv run normia examples/garden_sheds.json   # run the application
uv run pytest                              # tests (no display needed)
uv run ruff format && uv run ruff check    # format and lint
uv add <package>                           # add a dependency (--dev for tools)
uv export --no-dev --no-hashes --format requirements-txt -o requirements.txt -q
```

Always go through `uv`; never call `pip`. `requirements.txt` is only for testers without `uv`: never edit
it, but regenerate it with the last command whenever a dependency changes.

# Layout

```
src/normia/core/      models, tree operations, comments, baselines (versions), annexes (national), checks, undo,
                      overview, settings, drafting (proposals, reasons), exports, pdf, storage,
                      markup (text to HTML), formulas, pictures, observations,
                      reports (Word), word_math (LaTeX to Word formulas);
                      later: exports, sync
src/normia/core/importing/
                      word.py (what Word shows), draft.py (tree), comments.py (comment tables),
                      batch.py (several files at once), metafile.py (WMF and EMF drawings to SVG),
                      source.py (where an import came from, finding the file again)
src/normia/manual/    user manual (manual.md, opened with F1) and its pictures
src/normia/fonts/     Liberation Sans for the PDF export, with its own licence (SIL OFL)
src/normia/gui/       PySide6: main window, tree, editor, comments, versions, observations, national annexes
tests/                test_core.py, test_import.py, test_baselines.py, test_markup.py,
                      test_observations.py, test_annexes.py, test_session.py, test_drafting.py,
                      test_gui.py; word_files.py builds invented files
tests/data/schemas/   one frozen file per released format version
tools/                manual_pictures.py (pictures of the manual, from the invented example),
                      wiki.py (pages of the GitHub wiki, made from the manual)
examples/             invented documents only
references/           local copies of real standards, ignored by git
```

# Tech stack

- Python 3.12 or later, `uv`, `pydantic` v2, `PySide6` (the `PySide6-Essentials` wheel).
- Formulas: `ziamath` (LaTeX to SVG). Pictures: `pillow`. No web engine: it would triple the size of the
  installers.
- Comment tables from PDF: `pypdfium2`, only used in `core/importing/pdf_table.py`
- Exports: pure Python libraries (`reportlab`, `python-docx`), so that PyInstaller builds cleanly
  without native C/GTK libraries.
- Shared database: PostgreSQL behind a web API. The desktop application never connects to Postgres.

# Vocabulary

- **Standard:** one document, such as one Eurocode part or one national annex.
- **Section:** a clause or subclause with its complete number, such as `8.2.1` or `A.3`. Sections nest.
- **Article:** one numbered paragraph, quoted as `8.2.1(3)`. It is the unit of editing, comments and
  history.
- **Version:** a complete state of the text (`Baseline` in the code), like a commit in git.
- **National choice:** what one country says about one article or annex of the standard.
- **Notes** are published with the paragraph. **Rationale** is background for drafters and is never
  published.

# Rules

1. **Core without Qt.** Nothing in `src/normia/core/` may import `PySide6`; a test checks it.
   Business rules belong in the core, where they can be tested without a window.
2. **Copyright.** CEN, ISO and national standards are copyrighted, and committee papers are
   confidential. Never commit their text, not even in a test, an example or a commit message. Use
   invented text.
3. **Identity.** A node's `id` never changes and is never reused. The number is only a label: never use
   it as a key.
4. **Numbers are never changed silently.** Other texts quote them. Renumbering must be an explicit
   action of the user.
5. **File format.** Every file carries `kind` and an integer `schema`. A format change needs a new
   version, a translation from the previous one in `storage.py` and a frozen example file. Never edit
   or remove an existing translation or example. Files from a newer version are refused.
6. **Never lose text.** Imports report what they could not read, saves are atomic, unknown fields are
   refused instead of dropped.
7. **Paths.** Use `pathlib.Path`, and `platformdirs` for user configuration and data. Never hardcode
   `/` or `\`. Open text files with an explicit `encoding="utf-8"`.
8. **Window layout.** Searchable tree on the left; editor and metadata inspector on the right.
9. **Undo.** Every change of the document must reach `MainWindow.setWindowModified(True)`: this is where undo
   notices it. Never change the document without it.
10. **Colours and icons** come from `gui/theme.py`, so that the light and the dark theme both work.
11. **Settings** are for this computer only and never hold content of a document. Tests use their own folder.
12. **Tests.** Every feature and every bug fix comes with a test.
13. **Manual.** When a change alters what the user sees or does, update `src/normia/manual/manual.md` in the
    same change, and run `uv run python tools/manual_pictures.py` if the window changed. Plain English, only
    what is built, pictures only of invented documents. The wiki is made from the manual by `tools/wiki.py`:
    never edit its manual pages by hand.

# Build and release

The installers are built on our own computers. GitHub can do it too, but its minutes are limited.
Each one must be built on its own system:

```
uv run python packaging/prepare.py                      # icons, licences, version
uv run pyinstaller packaging/normia.spec --noconfirm    # dist/normia
dist/normia/normia --self-test some_folder              # result.txt must say OK
packaging/linux.sh dist/normia installers               # .deb
packaging/appimage.sh dist/normia installers path/to/appimagetool-x86_64.AppImage
packaging/macos.sh dist/normia.app installers           # .dmg, on a Mac
powershell -ExecutionPolicy Bypass -File packaging\windows.ps1     # all steps, on Windows
```

- `.github/workflows/installers.yml` does the same on the systems chosen when it is started (by default only
  macOS for Apple silicon), **only when started by hand**. Never start it without being asked: macOS minutes
  count ten times.
- To release: `uv version --bump minor`, commit, then tag the commit with `v` and the version.
- `appimagetool` is kept on the build computer, never downloaded by a script, and runs in a closed box.
- On Linux no system library is packed, so that the program also runs on older systems. If a new package needs
  another one, add it to the dependencies in `packaging/linux.sh`.
- The self-test runs the packaged program. Extend `gui/selftest.py` when a new library needs its own data files.
- The installers are not signed yet.
