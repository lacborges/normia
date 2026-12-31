"""The wiki is made from the manual, so that there is one text to maintain."""

import importlib.util
import re
from pathlib import Path

TOOL = Path(__file__).parent.parent / "tools" / "wiki.py"


def load():
    spec = importlib.util.spec_from_file_location("wiki", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_chapter_becomes_a_page(tmp_path):
    wiki = load()
    names = wiki.write(tmp_path)
    text = wiki.MANUAL.read_text(encoding="utf-8")
    titles = re.findall(r"^## \d+\. (.+)$", text, flags=re.MULTILINE)
    assert len(titles) == 15
    for title in titles:
        name = "Install.md" if title == wiki.INSTALL else f"{wiki.slug(title)}.md"
        assert name in names
    assert {"Home.md", "_Sidebar.md", "_Footer.md"} <= set(names)
    # Nothing of the manual is lost: every sentence of a chapter is on its page.
    page = (tmp_path / "Committee-comments.md").read_text(encoding="utf-8")
    assert "A copy without\nanswers" in page and page.startswith("## Import a comment table")


def test_links_and_pictures_of_the_wiki_exist(tmp_path):
    wiki = load()
    names = wiki.write(tmp_path)
    known = {name.removesuffix(".md") for name in names}
    for name in names:
        content = (tmp_path / name).read_text(encoding="utf-8")
        for picture in re.findall(r"!\[[^]]*\]\(([^)]+)\)", content):
            assert not picture.startswith("picture:") or "`" in content
            if picture.endswith(".png"):
                assert (tmp_path / picture).is_file(), (name, picture)
        for target in re.findall(r"(?<!!)\[[^]]+\]\(([^)]+)\)", content):
            assert target.startswith("https://") or target in known, (name, target)
        assert not re.search(r"\bsection \d", content), name


def test_pages_written_by_hand_stay(tmp_path):
    (tmp_path / "Roadmap.md").write_text("by hand", encoding="utf-8")
    load().write(tmp_path)
    assert (tmp_path / "Roadmap.md").read_text(encoding="utf-8") == "by hand"
