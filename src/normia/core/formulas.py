"""Draw LaTeX formulas as SVG."""

from __future__ import annotations

import re
from dataclasses import dataclass

import ziamath

# Qt only reads the older version of SVG.
ziamath.config.svg2 = False


class FormulaError(Exception):
    pass


@dataclass(frozen=True)
class DrawnFormula:
    svg: str
    width: float
    height: float
    descent: float  # part of the height that is below the line of text


_TOKEN = re.compile(r"\\(?:mathrm|text)\{[^{}]*\}|\\[A-Za-z]+|[_^]\{|[{}]|[A-Za-z]{2,}")
_WORDS = {"for", "and", "or", "if", "with", "where", "but", "not"}


def _upright_words(latex: str) -> str:
    """Letters side by side are a name in an index ("eff"), and "for" is a word."""
    inside: list[bool] = []  # for each open brace: is it an index?

    def replace(match: re.Match) -> str:
        token = match[0]
        if token in ("_{", "^{"):
            inside.append(True)
        elif token == "{":
            inside.append(any(inside[-1:]))
        elif token == "}":
            del inside[-1:]
        elif not token.startswith("\\"):
            if any(inside[-1:]):
                return rf"\mathrm{{{token}}}"
            if token in _WORDS:
                return rf"\text{{ {token} }}"
        return token

    return _TOKEN.sub(replace, latex)


def draw_formula(latex: str, size: float, colour: str, display: bool = False) -> DrawnFormula:
    """``size`` is the height of the letters in pixels."""
    latex = prepare(latex)
    try:
        drawing = ziamath.Latex(latex, size=size, color=colour, inline=not display)
        width, height = drawing.getsize()
        return DrawnFormula(drawing.svg(), width, height, max(-drawing.getyofst(), 0.0))
    except Exception as error:  # the library raises many kinds of errors for wrong LaTeX
        raise FormulaError(str(error) or type(error).__name__) from error


def prepare(latex: str) -> str:
    """Adapt the LaTeX of the texts to what the libraries expect."""
    # A comma between digits is a decimal sign, not the end of a list.
    latex = re.sub(r"(?<=\d),(?=\d)", r"{,}", latex)
    latex = re.sub(r"(?<!\\)%", r"\\%", latex)
    return _upright_words(latex)
