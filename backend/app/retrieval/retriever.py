"""From a question to the passages that may answer it."""

import math
import re
from dataclasses import dataclass, replace

from app.retrieval.index import Candidate, HybridIndex
from app.retrieval.language import terms
from app.retrieval.models import Embedder, Reranker
from app.retrieval.store import Passage, PassageStore

# "¿Y en Berlín?", "and for two cups?": the subject is in the previous question
_FOLLOW_UP = re.compile(r"^\W*(?:y|pero|entonces|and|but|so|then|what about)\s", re.IGNORECASE)

# The final score adds the cross-encoder and the cosine; weight and curve come from ``evals/``
_SIMILARITY_WEIGHT = 60.0
_MIDPOINT = 48.0
_SLOPE = 2.5


@dataclass(frozen=True, slots=True)
class RetrieverOptions:
    candidates: int = 12
    limit: int = 5
    min_relevance: float = 0.06
    # Passages far below the best one only distract the model
    min_share_of_best: float = 0.15


@dataclass(frozen=True, slots=True)
class SearchResult:
    passages: list[Passage]
    library_is_empty: bool = False
    # False when not even the best passage is about the question
    is_relevant: bool = True


class Retriever:
    def __init__(
        self,
        store: PassageStore,
        embedder: Embedder,
        reranker: Reranker | None,
        signature: str,
        options: RetrieverOptions,
    ):
        self._store = store
        self._embedder = embedder
        self._reranker = reranker
        self._signature = signature
        self._options = options
        self._index = HybridIndex(store.load_segment)

    def search(self, question: str, previous_question: str | None = None) -> SearchResult:
        self._index.sync(lambda: self._store.current_versions(self._signature))
        if not len(self._index):
            return SearchResult([], library_is_empty=True, is_relevant=False)
        query = standalone_question(question, previous_question)
        candidates = self._index.search(
            self._embedder.embed_query(query), query, self._options.candidates
        )
        ranked = self._rank(query, candidates)
        best = ranked[0].relevance if ranked else 0.0
        enough = best * self._options.min_share_of_best
        return SearchResult(
            [p for p in ranked[: self._options.limit] if p.relevance >= enough],
            is_relevant=best >= self._options.min_relevance,
        )

    def _rank(self, query: str, candidates: list[Candidate]) -> list[Passage]:
        found = self._store.passages([c.chunk_id for c in candidates])
        # A document deleted during the search leaves candidates without passage
        pairs = [(found[c.chunk_id], c) for c in candidates if c.chunk_id in found]
        if self._reranker is None:
            return [replace(p, relevance=_relevance(0.0, c.similarity)) for p, c in pairs]
        logits = self._reranker.score(query, [p.in_context for p, _ in pairs])
        scored = [
            replace(p, relevance=_relevance(logit, c.similarity))
            for (p, c), logit in zip(pairs, logits, strict=True)
        ]
        return sorted(scored, key=lambda p: p.relevance, reverse=True)


def _relevance(logit: float, similarity: float) -> float:
    """0 to 1; around 0.5 the passage answers the question as often as not."""
    score = logit + _SIMILARITY_WEIGHT * similarity
    return 1 / (1 + math.exp((_MIDPOINT - score) / _SLOPE))


def standalone_question(question: str, previous: str | None) -> str:
    """Add the previous question to one that is not understood without it."""
    if previous and (_FOLLOW_UP.match(question) or not _names_a_subject(question)):
        return f"{previous} {question}"
    return question


def _names_a_subject(question: str) -> bool:
    found = terms(question)
    return len(found) > 1 or any(not term.isalpha() for term in found)
