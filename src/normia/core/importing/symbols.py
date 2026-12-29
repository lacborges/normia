"""The Symbol font: Word stores its Greek letters as private codes."""

from __future__ import annotations

_SYMBOL = dict(
    zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "αβχδεφγηιϕκλμνοπθρστυϖωξψζΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ",
        strict=True,
    )
)
_SYMBOL |= {chr(c): chr(c) for c in range(0x20, 0x40)} | {"-": "−", "*": "∗"}
_SYMBOL |= dict(zip("\"$'@\\^~", "∀∃∋≅∴⊥∼", strict=True))
_SYMBOL |= {
    chr(code): char
    for code, char in {
        0x5B: "[", 0x5D: "]", 0x7B: "{", 0x7C: "|", 0x7D: "}", 0xA2: "′", 0xA3: "≤", 0xA5: "∞",
        0xAB: "↔", 0xAC: "←", 0xAD: "↑", 0xAE: "→", 0xAF: "↓", 0xB0: "°", 0xB1: "±", 0xB2: "″",
        0xB3: "≥", 0xB4: "×", 0xB5: "∝", 0xB6: "∂", 0xB7: "•", 0xB8: "÷", 0xB9: "≠", 0xBA: "≡",
        0xBB: "≈", 0xBC: "…", 0xC6: "∅", 0xCE: "∈", 0xD0: "∠", 0xD1: "∇", 0xD6: "√", 0xD7: "⋅",
        0xDE: "⇒", 0xE5: "∑", 0xF2: "∫", 0xA6: "ƒ", 0xC4: "⊗", 0xC5: "⊕", 0xC7: "∩", 0xC8: "∪",
        0xD5: "∏", 0xD8: "¬", 0xD9: "∧", 0xDA: "∨", 0xDB: "⇔", 0xDC: "⇐", 0xDD: "⇑", 0xDF: "⇓",
        0xE1: "〈", 0xF1: "〉", 0xBD: "|", 0xBE: "―", 0xA1: "ϒ", 0xC3: "℘", 0xC0: "ℵ",
        # Pieces of large brackets, put one above the other by formula editors.
        0xE6: "⎛", 0xE7: "⎜", 0xE8: "⎝", 0xE9: "⎡", 0xEA: "⎢", 0xEB: "⎣", 0xEC: "⎧", 0xED: "⎨",
        0xEE: "⎩", 0xEF: "⎪", 0xF3: "⌠", 0xF4: "⎮", 0xF5: "⌡", 0xF6: "⎞", 0xF7: "⎟", 0xF8: "⎠",
        0xF9: "⎤", 0xFA: "⎥", 0xFB: "⎦", 0xFC: "⎫", 0xFD: "⎬", 0xFE: "⎭",
    }.items()
}  # fmt: skip

# The font "MT Extra" of Equation Editor and MathType. Only the signs whose meaning is certain:
# the others are reported.
_MT_EXTRA = {"&": "˙", "l": "ℓ"}

# Character sets of Windows fonts, for the drawings of old formula editors.
CODE_PAGES = {
    0: "cp1252", 161: "cp1253", 162: "cp1254", 177: "cp1255", 178: "cp1256", 186: "cp1257",
    204: "cp1251", 238: "cp1250",
}  # fmt: skip


def mt_extra_text(text: str, unknown: set[str]) -> str:
    result = []
    for char in text:
        code = chr(ord(char) & 0xFF)
        if code.isspace():
            result.append(" ")
        elif code in _MT_EXTRA:
            result.append(_MT_EXTRA[code])
        else:
            unknown.add(f"sign {ord(code):#04x} of the font MT Extra")
            result.append("")
    return "".join(result)


def _is_private(char: str) -> bool:
    return 0xF000 <= ord(char) <= 0xF0FF


def symbol_text(text: str, symbol_font: bool, unknown: set[str] | None = None) -> str:
    """Replace characters of the Symbol font by the ones the reader sees."""
    result = []
    for char in text:
        if _is_private(char) or (symbol_font and ord(char) < 0x100):
            code = chr(ord(char) & 0xFF)
            if code not in _SYMBOL and unknown is not None:
                unknown.add(f"U+{ord(char):04X}")
            char = _SYMBOL.get(code, "�")
        result.append(char)
    return "".join(result)
