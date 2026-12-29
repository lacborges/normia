"""The record of where an import came from, and finding that file again."""

from __future__ import annotations

import hashlib
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from normia.core.models import Source

ENDINGS = (".docx", ".pdf")


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _normia_version() -> str:
    try:
        return version("normia")
    except PackageNotFoundError:
        return ""


def describe(path: Path, kind: str, saved: str = "", options: str = "") -> Source:
    """What is known about an imported file. Only its name is kept, never its folder."""
    return Source(
        file=path.name,
        kind=kind,
        saved=saved,
        size=path.stat().st_size,
        sha256=fingerprint(path),
        imported=datetime.now().strftime("%Y-%m-%d %H:%M"),
        normia=_normia_version(),
        options=options,
    )


def find_file(source: Source, folder: Path) -> list[Path]:
    """The files in the folder and its subfolders that are exactly the imported one.

    Only files of the same size are read, so that a large folder is searched quickly.
    """
    if not source.sha256:
        return []
    found = []
    for path in sorted(folder.rglob("*")):
        try:
            if (
                path.suffix.casefold() in ENDINGS
                and path.is_file()
                and path.stat().st_size == source.size
                and fingerprint(path) == source.sha256
            ):
                found.append(path)
        except OSError:
            continue  # a file that cannot be read is not the one
    return found


def summary(source: Source | None) -> str:
    """One line for the window."""
    if source is None:
        return "Not imported from a file, or imported before normia recorded the sources"
    saved = f", saved {source.saved}" if source.saved else ""
    return f"{source.file} ({source.kind}{saved}), imported {source.imported}"


def details(source: Source) -> list[tuple[str, str]]:
    """Every recorded fact, in reading order."""
    rows = [
        ("File", source.file),
        ("Kind", source.kind),
        ("Last saved", source.saved or "unknown"),
        ("Size", f"{source.size:,} bytes".replace(",", " ")),
        ("Fingerprint (SHA-256)", source.sha256),
        ("Imported", source.imported),
        ("By normia", source.normia or "unknown"),
    ]
    if source.options:
        rows.append(("Choices", source.options))
    rows.append(("Reported", "\n".join(source.remarks) or "nothing"))
    return rows


def all_sources(standard) -> list[tuple[str, Source | None]]:
    """The current text, the versions from the newest, then each copy of each comment table."""
    found: list[tuple[str, Source | None]] = [
        (f"Current text: {standard.version or 'untitled'}", standard.source)
    ]
    found += [(f"Version: {b.title}", b.source) for b in reversed(standard.baselines)]
    for group in standard.comment_rounds:
        found += [(f"Comments: {group.title}", source) for source in group.sources]
    return found
