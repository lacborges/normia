"""Make the files the installers need: icons, the list of licences, and the version.

Run with "uv run python packaging/prepare.py" before PyInstaller.
"""

from __future__ import annotations

import os
import re
import sys
from importlib import metadata
from pathlib import Path

if sys.platform == "linux":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from normia.gui.theme import app_icon  # noqa: E402

FOLDER = Path(__file__).parent / "generated"


def make_icons() -> None:
    app = QGuiApplication([])
    icon = app_icon()
    icon.addPixmap(icon.pixmap(256, 256).scaled(512, 512))
    path = FOLDER / "normia.png"
    icon.pixmap(256, 256).save(str(path))
    image = Image.open(path).convert("RGBA")
    image.save(FOLDER / "normia.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    image.resize((1024, 1024), Image.Resampling.LANCZOS).save(FOLDER / "normia.icns")
    app.quit()


def runtime_packages() -> list[str]:
    """normia and everything it needs when it runs, without the development tools."""
    found: dict[str, None] = {}
    waiting = ["normia"]
    while waiting:
        name = waiting.pop(0)
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in found:
            continue
        try:
            needs = metadata.requires(name) or []
        except metadata.PackageNotFoundError:
            continue  # for another system
        found[key] = None
        waiting += [re.match(r"[\w.-]+", n)[0] for n in needs if "extra ==" not in n]
    return [name for name in found if name != "normia"]


def make_licences() -> None:
    parts = []
    for name in sorted(runtime_packages()):
        distribution = metadata.distribution(name)
        info = distribution.metadata
        licence = info.get("License-Expression") or info.get("License") or ""
        licence = licence.split("\n")[0][:80] or next(
            (c for c in info.get_all("Classifier", []) if c.startswith("License")), "see its site"
        )
        texts = [
            file.read_text(encoding="utf-8")
            for file in distribution.files or []
            if re.search(r"(licen[cs]e|copying|notice)[^/]*$", str(file), re.IGNORECASE)
            and file.suffix.lower() in ("", ".txt", ".md", ".rst", ".bsd", ".mit")
            and Path(file.locate()).is_file()
        ]
        parts.append(
            f"{'=' * 78}\n{name} {distribution.version}\n{licence}\n\n" + "\n\n".join(texts)
        )
    fonts = Path("src/normia/fonts/LICENSE-Liberation.txt").read_text(encoding="utf-8")
    parts.append(f"{'=' * 78}\nLiberation Sans (font)\n\n{fonts}")
    parts.append(
        f"{'=' * 78}\nQt and PySide6 are used under the GNU Lesser General Public License, version "
        "3. Their libraries are separate files in the folder of normia and can be replaced.\n"
        "Source code: https://download.qt.io and https://code.qt.io\n\nPython "
        "is used under the Python Software Foundation License: https://docs.python.org/3/license.html\n"
    )
    (FOLDER / "THIRD_PARTY.txt").write_text("\n\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    make_icons()
    make_licences()
    (FOLDER / "version.txt").write_text(metadata.version("normia"), encoding="utf-8")
    print("prepared normia", metadata.version("normia"))
