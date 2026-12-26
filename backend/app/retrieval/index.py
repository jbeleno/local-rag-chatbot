"""In-memory hybrid index: exact cosine similarity plus BM25."""

import math
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime

import numpy as np

from app.retrieval.language import terms

_K1 = 1.2
_B = 0.75
_EXACT_PLACES = 3
_SYNC_ATTEMPTS = 3

# A version and the moment it was indexed: indexing it again makes a different segment
SegmentKey = tuple[int, datetime]


@dataclass(frozen=True, slots=True)
class Segment:
    """The searchable chunks of one document version. Never changes once built."""

    chunk_ids: np.ndarray
    vectors: np.ndarray
    lengths: np.ndarray
    postings: dict[str, tuple[np.ndarray, np.ndarray]]

    @classmethod
    def build(cls, chunk_ids: Iterable[int], texts: list[str], vectors: np.ndarray) -> "Segment":
        counts = [Counter(terms(text)) for text in texts]
        rows: dict[str, tuple[list[int], list[int]]] = {}
        for row, counter in enumerate(counts):
            for term, frequency in counter.items():
                positions, frequencies = rows.setdefault(term, ([], []))
                positions.append(row)
                frequencies.append(frequency)
        return cls(
            chunk_ids=np.fromiter(chunk_ids, dtype=np.int64, count=len(texts)),
            vectors=vectors.astype(np.float32, copy=False),
            lengths=np.array([c.total() for c in counts], dtype=np.float32),
            postings={
                term: (np.array(p, dtype=np.int32), np.array(f, dtype=np.float32))
                for term, (p, f) in rows.items()
            },
        )


@dataclass(frozen=True, slots=True)
class Candidate:
    chunk_id: int
    similarity: float


@dataclass(slots=True)
class _Snapshot:
    segments: dict[SegmentKey, Segment] = field(default_factory=dict)
    chunk_ids: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.int64))
    vectors: np.ndarray = field(default_factory=lambda: np.empty((0, 0), dtype=np.float32))
    offsets: list[int] = field(default_factory=list)
    average_length: float = 1.0


class HybridIndex:
    """Mirrors the current versions stored in the database, which is the only source of truth."""

    def __init__(self, load_segment: Callable[[int], Segment | None]):
        self._load_segment = load_segment
        self._lock = threading.Lock()
        self._snapshot = _Snapshot()

    def __len__(self) -> int:
        return len(self._snapshot.chunk_ids)

    def sync(self, current: Callable[[], Iterable[SegmentKey]]) -> None:
        """Load what is missing and drop what is no longer current."""
        if set(current()) == self._snapshot.segments.keys():
            return
        with self._lock:
            # A version replaced while it was being loaded has no segment: the list is read again
            for _ in range(_SYNC_ATTEMPTS):
                known = self._snapshot.segments
                wanted = set(current())
                if wanted == known.keys():
                    return
                found = {key: known.get(key) or self._load_segment(key[0]) for key in wanted}
                self._snapshot = _build_snapshot(
                    {key: segment for key in sorted(found) if (segment := found[key]) is not None}
                )

    def search(self, query_vector: np.ndarray, query: str, limit: int) -> list[Candidate]:
        snapshot = self._snapshot
        if not len(snapshot.chunk_ids):
            return []
        similarity = snapshot.vectors @ query_vector
        by_meaning = _top(similarity, limit)
        by_words = _top(_bm25(snapshot, terms(query)), limit, positive=True)
        rows = fuse(by_meaning, by_words)[:limit]
        # An exact code or name always gets a place, however far its meaning seems
        exact = [row for row in by_words[:_EXACT_PLACES] if row not in rows]
        rows = rows[: limit - len(exact)] + exact
        return [Candidate(int(snapshot.chunk_ids[r]), float(similarity[r])) for r in rows]


def fuse(by_meaning: list[int], by_words: list[int]) -> list[int]:
    """Reciprocal rank fusion; the constants are the ones that won in ``evals/``."""
    scores: dict[int, float] = {}
    for weight, ranking in ((1.0, by_meaning), (0.5, by_words)):
        for rank, row in enumerate(ranking, start=1):
            scores[row] = scores.get(row, 0.0) + weight / (10 + rank)
    return sorted(scores, key=lambda row: scores[row], reverse=True)


def _build_snapshot(segments: dict[SegmentKey, Segment]) -> _Snapshot:
    if not any(len(segment.chunk_ids) for segment in segments.values()):
        return _Snapshot(segments=segments)
    parts = list(segments.values())
    ends = np.cumsum([len(s.chunk_ids) for s in parts]).tolist()
    starts = [0, *ends[:-1]]
    vectors = np.concatenate([s.vectors for s in parts if len(s.chunk_ids)])
    return _Snapshot(
        # Each segment keeps a view of the joined matrix instead of its own copy
        segments={
            key: replace(segment, vectors=vectors[start:end])
            for (key, segment), start, end in zip(segments.items(), starts, ends, strict=True)
        },
        chunk_ids=np.concatenate([s.chunk_ids for s in parts]),
        vectors=vectors,
        offsets=starts,
        average_length=float(np.concatenate([s.lengths for s in parts]).mean()),
    )


def _bm25(snapshot: _Snapshot, query_terms: list[str]) -> np.ndarray:
    total = len(snapshot.chunk_ids)
    scores = np.zeros(total, dtype=np.float32)
    parts = list(snapshot.segments.values())
    for term in dict.fromkeys(query_terms):
        found = [
            (offset, segment, segment.postings[term])
            for offset, segment in zip(snapshot.offsets, parts, strict=True)
            if term in segment.postings
        ]
        documents = sum(len(rows) for _, _, (rows, _) in found)
        rarity = math.log(1 + (total - documents + 0.5) / (documents + 0.5))
        for offset, segment, (rows, frequency) in found:
            norm = _K1 * (1 - _B + _B * segment.lengths[rows] / snapshot.average_length)
            scores[rows + offset] += rarity * frequency * (_K1 + 1) / (frequency + norm)
    return scores


def _top(scores: np.ndarray, limit: int, *, positive: bool = False) -> list[int]:
    count = min(limit, len(scores))
    best = np.argpartition(-scores, count - 1)[:count]
    ordered = best[np.argsort(-scores[best], kind="stable")]
    return [int(row) for row in ordered if not positive or scores[row] > 0]
