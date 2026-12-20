# normia

A desktop application for people who draft technical standards. Edit a standard paragraph by paragraph,
keep the reasons behind the text, and follow its evolution.

Early version: it imports Word drafts and committee comment tables, shows each comment beside its
paragraph, and saves everything as JSON. Exports, PDF imports and shared projects are planned, see
[SPEC.md](SPEC.md).

## Try it

Install [uv](https://docs.astral.sh/uv/), then:

```
uv run normia examples/garden_sheds.json
```

To import your own files: **File > Import > Draft from Word**, then **Comment table from Word**.

## Contribute

```
uv run pytest
uv run ruff format && uv run ruff check
```

Never add text from real standards or committee papers: they are copyrighted or confidential.

Licence: AGPL-3.0.
