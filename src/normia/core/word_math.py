"""Write LaTeX formulas as real Word formulas, which can be edited in Word."""

from __future__ import annotations

from docx.oxml import parse_xml
from latex2mathml.converter import convert
from lxml import etree

from normia.core.formulas import FormulaError, prepare

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_ACCENTS = {
    "˙": "\u0307", ".": "\u0307", "¨": "\u0308", "^": "\u0302", "~": "\u0303", "˜": "\u0303",
    "¯": "\u0305", "―": "\u0305", "‾": "\u0305", "→": "\u20d7", "⃗": "\u20d7",
}  # fmt: skip


def word_formula(latex: str):
    """The XML element of the formula, to be appended to a Word paragraph."""
    try:
        root = etree.fromstring(convert(prepare(latex)).encode())
    except Exception as error:  # the library raises many kinds of errors for wrong LaTeX
        raise FormulaError(str(error) or type(error).__name__) from error
    result = etree.Element(f"{{{M}}}oMath", nsmap={"m": M, "w": W})
    _write(root, result)
    # Through the parser of python-docx, so that the element fits in its documents.
    return parse_xml(etree.tostring(result))


def _add(parent, name: str):
    return etree.SubElement(parent, f"{{{M}}}{name}")


def _part(parent, name: str, source) -> None:
    _write(source, _add(parent, name))


def _property(parent, group: str, name: str, value: str) -> None:
    _add(_add(parent, group), name).set(f"{{{M}}}val", value)


def _write(source, target) -> None:
    name = etree.QName(source).localname
    children = list(source)
    if name in ("mi", "mn", "mo", "mtext"):
        text = source.text or ""
        if text:
            run = _add(target, "r")
            if name == "mtext" or source.get("mathvariant") == "normal" or len(text) > 1:
                _property(run, "rPr", "sty", "p")
            piece = _add(run, "t")
            piece.text = text
            piece.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    elif name == "mfrac":
        fraction = _add(target, "f")
        _part(fraction, "num", children[0])
        _part(fraction, "den", children[1])
    elif name in ("msub", "msup", "msubsup"):
        element = _add(target, {"msub": "sSub", "msup": "sSup", "msubsup": "sSubSup"}[name])
        names = {"msub": ["sub"], "msup": ["sup"], "msubsup": ["sub", "sup"]}[name]
        for part, child in zip(["e", *names], children, strict=True):
            _part(element, part, child)
    elif name == "msqrt":
        root = _add(target, "rad")
        _property(root, "radPr", "degHide", "1")
        _add(root, "deg")
        _write_all(children, _add(root, "e"))
    elif name == "mroot":
        root = _add(target, "rad")
        _part(root, "deg", children[1])
        _part(root, "e", children[0])
    elif name == "mover" and (children[1].text or "").strip() in _ACCENTS:
        accent = _add(target, "acc")
        _property(accent, "accPr", "chr", _ACCENTS[children[1].text.strip()])
        _part(accent, "e", children[0])
    elif name in ("munder", "mover"):
        limit = _add(target, "limLow" if name == "munder" else "limUpp")
        _part(limit, "e", children[0])
        _part(limit, "lim", children[1])
    elif name == "munderover":
        upper = _add(target, "limUpp")
        lower = _add(_add(upper, "e"), "limLow")
        _part(lower, "e", children[0])
        _part(lower, "lim", children[1])
        _part(upper, "lim", children[2])
    else:
        _write_all(children, target)


def _write_all(children, target) -> None:
    for child in children:
        _write(child, target)
