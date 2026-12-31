"""Make the pages of the GitHub wiki from the user manual.

    uv run python tools/wiki.py some_folder

The manual inside normia (src/normia/manual/manual.md) is the only text to maintain: each of its
chapters becomes one wiki page, with the pictures. The folder is then pushed to the wiki, which is
a git repository of its own (normia.wiki.git). Pages written by hand in the wiki are not touched,
as long as they have other names.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "src" / "normia" / "manual" / "manual.md"
RELEASES = "https://github.com/lacborges/normia/releases"
INSTALL = "Install and start"

HOME = """\
**normia** is a desktop application for people who draft technical standards. First target: the
2nd generation of the Eurocodes and their national annexes.

{introduction}

![The main window](images/window.png)

## Get normia

[Install normia](Install) on Windows, macOS or Linux. It is free software under the
[AGPL-3.0 licence](https://github.com/lacborges/normia/blob/main/LICENSE).

## User manual

{chapters}

The same manual opens inside normia with **F1**.

## Take part

Problems and ideas are welcome as [issues](https://github.com/lacborges/normia/issues). Never
attach text from real standards or committee papers: they are copyrighted or confidential.
"""

NOTE = (
    "The pages of the user manual are made from the manual inside normia. To change one, edit "
    "[manual.md](https://github.com/lacborges/normia/blob/main/src/normia/manual/manual.md), "
    "not the wiki."
)


def slug(title: str) -> str:
    """The name of a wiki page: GitHub shows the hyphens as spaces."""
    return re.sub(r"[^\w]+", "-", title).strip("-")


def chapters(text: str) -> tuple[str, list[tuple[str, str]]]:
    """The introduction, then (title, body) of each chapter, in order."""
    parts = re.split(r"^## \d+\. (.+)$", text, flags=re.MULTILINE)
    introduction = parts[0].split("**Contents**")[0]
    introduction = re.sub(r"^# .+$", "", introduction, flags=re.MULTILINE).strip()
    bodies = [body.strip() for body in parts[2::2]]
    return introduction, list(zip(parts[1::2], bodies, strict=True))


def _page(body: str, titles: list[str]) -> str:
    body = re.sub(r"^###", "##", body, flags=re.MULTILINE)  # the chapter title is the page title

    def link(found: re.Match) -> str:
        """The chapters have no numbers in the wiki, so "section 4" becomes a link."""
        title = titles[int(found[1]) - 1]
        return f"[{title}]({'Install' if title == INSTALL else slug(title)})"

    body = re.sub(r"\bsection (\d+)\b", link, body)
    return re.sub(r"(!\[[^]]*\]\()([\w.]+\.png\))", r"\1images/\2", body)


def pages(text: str) -> dict[str, str]:
    """File name and content of every generated page."""
    introduction, found = chapters(text)
    introduction = introduction.split("\n\n")[0]  # the rest is about the manual itself
    titles = [title for title, _ in found]
    manual = [(title, body) for title, body in found if title != INSTALL]
    install = next(body for title, body in found if title == INSTALL)
    links = "\n".join(f"{n}. [{title}]({slug(title)})" for n, (title, _) in enumerate(manual, 1))
    result = {
        "Home.md": HOME.format(introduction=introduction, chapters=links),
        "Install.md": _page(install, titles)
        + f"\n\nIf the [Releases]({RELEASES}) page is still empty, the first release is being "
        "prepared.\n\nThen go on with [The window](The-window).\n",
        "_Sidebar.md": "**[Home](Home)**\n\n**[Install](Install)**\n\n**User manual**\n\n"
        + links
        + "\n",
        "_Footer.md": NOTE + "\n",
    }
    for position, (title, body) in enumerate(manual):
        before = manual[position - 1][0] if position else None
        after = manual[position + 1][0] if position + 1 < len(manual) else None
        steps = [f"← [{before}]({slug(before)})" if before else "← [Home](Home)"]
        if after:
            steps.append(f"[{after}]({slug(after)}) →")
        result[f"{slug(title)}.md"] = _page(body, titles) + "\n\n---\n\n" + " | ".join(steps) + "\n"
    return result


def write(folder: Path) -> list[str]:
    """Write the pages and the pictures. Other files in the folder stay."""
    made = pages(MANUAL.read_text(encoding="utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in made.items():
        (folder / name).write_text(content, encoding="utf-8")
    pictures = folder / "images"
    pictures.mkdir(exist_ok=True)
    for picture in sorted(MANUAL.parent.glob("*.png")):
        shutil.copyfile(picture, pictures / picture.name)
    return sorted(made)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for name in write(Path(sys.argv[1])):
        print("written", name)
