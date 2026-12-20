# PyInstaller: uv run pyinstaller packaging/normia.spec --noconfirm
# Makes a folder, not a single file: it starts faster, and the Qt libraries stay replaceable,
# which their licence asks for.
import sys
from pathlib import Path

import docx
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parent
generated = root / "packaging" / "generated"
version = (generated / "version.txt").read_text()

datas = [
    (str(root / "LICENSE"), "."),
    (str(generated / "THIRD_PARTY.txt"), "."),
    *collect_data_files("normia"),
    *collect_data_files("ziamath"),
    *collect_data_files("ziafont"),
    *collect_data_files("latex2mathml"),
    *collect_data_files("docx"),
    # python-docx looks for its templates through this folder, so it must exist.
    (str(Path(docx.__file__).parent / "parts" / "__init__.py"), "docx/parts"),
    *copy_metadata("normia"),
]
icon = {"win32": "normia.ico", "darwin": "normia.icns"}.get(sys.platform, "normia.png")

analysis = Analysis(
    [str(root / "packaging" / "start.py")],
    datas=datas,
    excludes=["tkinter", "pytest", "PIL.ImageQt", "numpy", "matplotlib"],
)
if sys.platform == "linux":
    # The libraries of the computer that builds would make the program fail on older ones. Every
    # desktop has its own; the .deb names them. The GTK plugin would need all of GTK: Qt has its
    # own file dialog.
    system = ("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")
    analysis.binaries = [
        item
        for item in analysis.binaries
        if not str(Path(item[1]).resolve()).startswith(system) and "qgtk3" not in item[0]
    ]
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    exclude_binaries=True,
    name="normia",
    console=False,
    icon=str(generated / icon),
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="normia")
if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="normia.app",
        icon=str(generated / icon),
        bundle_identifier="org.normia.normia",
        version=version,
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "14.0"},
    )
