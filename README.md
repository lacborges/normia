# normia

A desktop application for people who draft technical standards. Edit a standard paragraph by paragraph,
keep the reasons behind the text, and follow its evolution.

Early version: it imports Word drafts with their formulas, tables and pictures, and committee comment tables.
It shows each comment beside its paragraph, keeps every version with its changes, records observations
with proposed texts, links the national annexes to the standard, exports to Word, PDF and Markdown, and saves
everything in one JSON file. Importing drafts from PDF and shared projects are planned, see
[SPEC.md](SPEC.md).

## Install

Download the installer of your system from the
[Releases](https://github.com/lacborges/normia/releases) page: `.exe` for Windows, `.dmg` for macOS 14 or later,
`.deb` for Ubuntu 22.04, Debian 12 or later, and `.AppImage` for other Linux systems (make it executable, then
start it). They contain everything, so Python is not needed. To build them yourself, see [CLAUDE.md](CLAUDE.md).

They are not signed yet, so the system warns at the first start:

- **Windows:** choose **More info**, then **Run anyway**.
- **macOS:** try to open normia once, then go to **System Settings > Privacy & Security** and choose
  **Open Anyway**.

## Manual

The [user manual](src/normia/manual/manual.md) explains every function. In normia, press **F1**.

## Try it from the source code

Install [uv](https://docs.astral.sh/uv/), then:

```
uv run normia examples/garden_sheds.json
```

Without uv, with Python 3.12 or later, from this folder:

```
python3 -m venv .venv-test
source .venv-test/bin/activate          # Windows: .venv-test\Scripts\activate
pip install -r requirements.txt
normia examples/garden_sheds.json
```

To import your own files, click **Import** on the start page and add all the drafts (Word) and comment
tables (Word or PDF) of one standard. When a new draft arrives later, use **File > Import > Newer version from Word**.

## Contribute

```
uv run pytest
uv run ruff format && uv run ruff check
```

Never add text from real standards or committee papers: they are copyrighted or confidential.

Licence: AGPL-3.0. The font Liberation Sans in `src/normia/fonts` has its own licence, the SIL Open Font License.
