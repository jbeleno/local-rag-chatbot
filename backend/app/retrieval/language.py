"""Words, stems and language detection for Spanish and English."""

import re
import unicodedata
from functools import lru_cache
from typing import Literal

import snowballstemmer

Language = Literal["es", "en"]

_STOPWORDS: dict[Language, frozenset[str]] = {
    "es": frozenset(
        """a al algo ante aunque aquel aquella como con contra cual cuales cuando cuanta cuantas
        cuanto cuantos de del desde donde dos e el ella ellas ellos en entre era es esa esas ese
        eso esos esta estan estar estas este esto estos fue ha han has hasta hay he la las le les
        lo los mas me mi mis mucho muy nada ni no nos o os otra otro para pero poco por porque
        puede puedo que quien quienes se ser si sido sin sobre son soy su sus tambien te tiene
        tienen tengo tu tus un una unas uno unos va y ya yo""".split()
    ),
    "en": frozenset(
        """a about after all also an and any are as at be been before being but by can could did
        do does for from get had has have her his how i if in into is it its just many me more
        much my no not of on or our out she so some than that the their them then there these
        they this those to was we were what when where which who whom why will with would you
        your""".split()
    ),
}
_ALL_STOPWORDS = _STOPWORDS["es"] | _STOPWORDS["en"]
_WORD = re.compile(r"[a-z0-9]+(?:[-.,/][a-z0-9]+)*")
_stem = lru_cache(maxsize=50_000)(snowballstemmer.stemmer("spanish").stemWord)


def fold(text: str) -> str:
    """Lowercase without accents, so ``extracción`` and ``extraccion`` match."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    """Folded words; codes and figures such as ``e-17`` or ``1.560`` stay whole."""
    return _WORD.findall(fold(text))


def terms(text: str) -> list[str]:
    """Stems of the words that carry meaning."""
    return [
        _stem(word) if word.isalpha() else word
        for word in words(text)
        if word not in _ALL_STOPWORDS
    ]


def detect_language(text: str, default: Language = "es") -> Language:
    """Count function words of each language; a tie keeps ``default``."""
    if re.search(r"[ñ¿¡áéíóú]", text.lower()):
        return "es"
    found = words(text)
    spanish = sum(word in _STOPWORDS["es"] for word in found)
    english = sum(word in _STOPWORDS["en"] for word in found)
    if spanish == english:
        return default
    return "es" if spanish > english else "en"
