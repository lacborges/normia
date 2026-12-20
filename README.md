# normia

A desktop application for people who draft technical standards. Edit a standard paragraph by paragraph,
keep the reasons behind the text, and follow its evolution.

Early version: it edits a structured standard and saves it as JSON. Imports, exports and shared projects
are planned, see [SPEC.md](SPEC.md).

## Try it

Install [uv](https://docs.astral.sh/uv/), then:

```
uv run normia examples/garden_sheds.json
```

## Contribute

```
uv run pytest
uv run ruff format && uv run ruff check
```

Never add text from real standards or committee papers: they are copyrighted or confidential.

Licence: AGPL-3.0.
