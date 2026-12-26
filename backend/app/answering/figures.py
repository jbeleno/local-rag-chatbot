"""Figures of an answer that its sources do not contain: the first sign of an invention."""

import re
from collections.abc import Sequence

from app.answering.citations import split_sentences, without_marks
from app.retrieval.language import fold

_FIGURE = re.compile(r"[a-z]*-?\d+(?:[.,:/-]\d+)*")
_UP_TO_TWENTY = (
    """un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis
    diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco
    veintiseis veintisiete veintiocho veintinueve""",
    """one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
    sixteen seventeen eighteen nineteen twenty""",
)
_TENS = (
    "diez veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa",
    "ten twenty thirty forty fifty sixty seventy eighty ninety",
)
_NUMBERS = {
    word: number * step
    for lists, step in ((_UP_TO_TWENTY, 1), (_TENS, 10))
    for names in lists
    for number, word in enumerate(names.split(), start=1)
}
_LETTERS = re.compile(r"[a-z]+")
_TENS_AND_UNITS = re.compile(r"([a-z]+ta|[a-z]+ty)(?: y |-| )([a-z]+)")


def unsupported_figures(answer: str, sources: Sequence[str]) -> list[str]:
    known = {figure for text in sources for figure in (*_figures(text), *_spelled(text))}
    plain = without_marks(answer)
    # Sentence by sentence, because the number of a list item is not a figure
    written = [f for start, end in split_sentences(plain) for f in _figures(plain[start:end])]
    return [figure for figure in dict.fromkeys(written) if figure not in known]


def _figures(text: str) -> list[str]:
    return [_canonical(figure) for figure in _FIGURE.findall(fold(text))]


def _canonical(figure: str) -> str:
    """``1.560`` and ``1560`` are the same amount, and so are ``0,26`` and ``0.26``."""
    return re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", figure).replace(",", ".").strip("-")


def _spelled(text: str) -> set[str]:
    """Figures of the numbers written with letters, up to 99: ``treinta y seis`` is 36."""
    found = {str(_NUMBERS[word]) for word in _LETTERS.findall(fold(text)) if word in _NUMBERS}
    for tens, units in _TENS_AND_UNITS.findall(fold(text)):
        if _NUMBERS.get(tens, 0) >= 20 and _NUMBERS.get(units, 10) < 10:
            found.add(str(_NUMBERS[tens] + _NUMBERS[units]))
    return found
