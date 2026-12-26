"""Does the passage with the answer reach the first positions?"""

from collections import defaultdict
from dataclasses import dataclass

from app.retrieval.models import OnnxReranker
from app.retrieval.retriever import Retriever, RetrieverOptions, SearchResult
from evals.dataset import EvalLibrary, Question, normalize


@dataclass(frozen=True, slots=True)
class Ranked:
    question: Question
    rank: int | None
    result: SearchResult


def run_search(library: EvalLibrary, questions: list[Question], rerank: bool) -> list[Ranked]:
    retriever = Retriever(
        library.store,
        library.embedder,
        OnnxReranker() if rerank else None,
        library.signature,
        RetrieverOptions(limit=10),
    )
    ranked = []
    for question in questions:
        previous = question.history[-1] if question.history else None
        result = retriever.search(question.question, previous)
        ranked.append(Ranked(question, _rank(question, result), result))
    return ranked


def _rank(question: Question, result: SearchResult) -> int | None:
    evidence = normalize(question.evidence)
    for rank, passage in enumerate(result.passages, start=1):
        if passage.filename == question.document and evidence in normalize(passage.text):
            return rank
    return None


def search_report(ranked: list[Ranked]) -> str:
    groups: dict[str, list[Ranked]] = defaultdict(list)
    for item in ranked:
        if item.question.is_answerable:
            for name in ("todas", f"corte: {item.question.split}", item.question.kind):
                groups[name].append(item)
    lines = [f"{'preguntas':24}{'n':>4}{'R@1':>7}{'R@3':>7}{'R@5':>7}{'MRR@10':>8}"]
    for name, items in groups.items():
        ranks = [item.rank for item in items]
        recalls = "".join(f"{_recall(ranks, k):7.2f}" for k in (1, 3, 5))
        lines.append(f"{name:24}{len(ranks):4}{recalls}{_mrr(ranks):8.3f}")
    refused = [r for r in ranked if not r.result.is_relevant]
    wrong = [r.question.id for r in refused if r.question.is_answerable]
    absent = sum(not r.question.is_answerable for r in ranked)
    lines.append(
        f"\nDescartadas sin llamar al modelo: {len(refused) - len(wrong)} de {absent} "
        f"sin respuesta; por error, {len(wrong)} con respuesta {wrong or ''}"
    )
    return "\n".join(lines)


def mean_reciprocal_rank(ranked: list[Ranked]) -> float:
    return _mrr([item.rank for item in ranked if item.question.is_answerable])


def _recall(ranks: list[int | None], k: int) -> float:
    return sum(rank is not None and rank <= k for rank in ranks) / len(ranks)


def _mrr(ranks: list[int | None]) -> float:
    return sum(1 / rank for rank in ranks if rank) / len(ranks)
