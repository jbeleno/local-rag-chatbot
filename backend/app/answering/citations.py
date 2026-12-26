"""Tie the answer to its sources: which passage backs each sentence, and what none of them says."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from app.retrieval.language import fold, terms
from app.retrieval.store import Passage

_MARK = re.compile(r"\s*\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'»”)*]*\s+|\s*\n+\s*|$")
_LIST_MARKER = re.compile(r"\s*(?:\d{1,3}[.)]|[-*•])(?:\s+|$)")
_FIGURE = re.compile(r"[a-z]*-?\d+(?:[.,:/-]\d+)*")

# Share of the words of a sentence that a passage must contain to back it
_MIN_SUPPORT = 0.5


@dataclass(frozen=True, slots=True)
class Citation:
    """Source ``number`` backs the answer with ``passage.text[start:end]``."""

    number: int
    passage: Passage
    start: int
    end: int


def cite(answer: str, sources: Sequence[str]) -> tuple[str, dict[int, str]]:
    """Number each sentence with the source that backs it.

    Returns the text with its marks and, for each source used, what it was used for.
    The marks come from comparing texts, not from the model: small models forget them
    or point at the wrong source.
    """
    plain = _MARK.sub("", answer).strip()
    vocabularies = [set(terms(source)) for source in sources]
    ranges = split_sentences(plain)
    backing = [_best_source(plain[start:end], vocabularies) for start, end in ranges]
    pieces: list[str] = []
    claims: dict[int, str] = {}
    position = 0
    for i, ((start, end), number) in enumerate(zip(ranges, backing, strict=True)):
        sentence = plain[start:end]
        if number is not None:
            claims[number] = f"{claims.get(number, '')} {sentence}".strip()
            following = ranges[i + 1][0] if i + 1 < len(ranges) else end
            same_paragraph = i + 1 < len(ranges) and "\n" not in plain[end:following]
            if not (same_paragraph and backing[i + 1] == number):
                body = sentence.rstrip(".!?…:;")
                sentence = f"{body} [{number}]{sentence[len(body) :]}"
        pieces += [plain[position:start], sentence]
        position = end
    return "".join(pieces) + plain[position:], dict(sorted(claims.items()))


def _best_source(sentence: str, vocabularies: Sequence[set[str]]) -> int | None:
    """Number, from 1, of the source that shares the most with the sentence."""
    wanted = set(terms(sentence))
    if not wanted:
        return None
    total = sum(map(_weight, wanted))
    support = [sum(map(_weight, wanted & words)) / total for words in vocabularies]
    best = max(range(len(support)), key=lambda i: support[i], default=None)
    return best + 1 if best is not None and support[best] >= _MIN_SUPPORT else None


def _weight(term: str) -> int:
    """A shared figure or code identifies a passage better than a shared word."""
    return 1 if term.isalpha() else 3


def best_quote(claim: str, text: str) -> tuple[int, int]:
    """Range of ``text``, one sentence or two in a row, that shares the most with the claim."""
    wanted = set(terms(claim))
    best, best_score = (0, len(text)), 0.0
    sentences = split_sentences(text)
    pairs = [(first[0], second[1]) for first, second in pairwise(sentences)]
    for start, end in (*sentences, *pairs):
        found = set(terms(text[start:end]))
        score = sum(map(_weight, wanted & found)) / (len(found) + 8) ** 0.5
        if score > best_score:
            best, best_score = (start, end), score
    return best


def split_sentences(text: str) -> list[tuple[int, int]]:
    ranges, start = [], 0
    for end in _SENTENCE_END.finditer(text):
        if marker := _LIST_MARKER.match(text, start, end.start()):
            start = marker.end()
        if text[start : end.start()].strip():
            ranges.append((start, end.start()))
        start = end.end()
    return ranges


def unsupported_figures(answer: str, sources: Sequence[str]) -> list[str]:
    """Figures and codes that no source contains: the first sign of an invention."""
    known = {figure for text in sources for figure in _figures(text)}
    written = _figures(_MARK.sub("", answer))
    return [figure for figure in dict.fromkeys(written) if figure not in known]


def _figures(text: str) -> list[str]:
    return [_canonical(figure) for figure in _FIGURE.findall(fold(text))]


def _canonical(figure: str) -> str:
    """``1.560`` and ``1560`` are the same amount, and so are ``0,26`` and ``0.26``."""
    return re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", figure).replace(",", ".").strip("-")
