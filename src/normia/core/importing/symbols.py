"""The Symbol font: Word stores its Greek letters as private codes."""

from __future__ import annotations

_SYMBOL = dict(
    zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "αβχδεφγηιϕκλμνοπθρστυϖωξψζΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ",
        strict=True,
    )
)
_SYMBOL |= {chr(c): chr(c) for c in range(0x20, 0x40)} | {"-": "−"}
_SYMBOL |= {
    chr(code): char
    for code, char in {
        0x5B: "[", 0x5D: "]", 0x7B: "{", 0x7C: "|", 0x7D: "}", 0xA2: "′", 0xA3: "≤", 0xA5: "∞",
        0xAB: "↔", 0xAC: "←", 0xAD: "↑", 0xAE: "→", 0xAF: "↓", 0xB0: "°", 0xB1: "±", 0xB2: "″",
        0xB3: "≥", 0xB4: "×", 0xB5: "∝", 0xB6: "∂", 0xB7: "•", 0xB8: "÷", 0xB9: "≠", 0xBA: "≡",
        0xBB: "≈", 0xBC: "…", 0xC6: "∅", 0xCE: "∈", 0xD0: "∠", 0xD1: "∇", 0xD6: "√", 0xD7: "⋅",
        0xDE: "⇒", 0xE5: "∑", 0xF2: "∫",
    }.items()
}  # fmt: skip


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
