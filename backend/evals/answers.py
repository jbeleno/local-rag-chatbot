"""Does the model say what the documents say, cite it, and admit what they do not say?"""

import re
import time
from dataclasses import dataclass

from app.answering.llm import Turn, Writer
from app.answering.service import Answer, Answerer
from app.core.config import Settings
from app.providers.catalog import CATALOG
from app.providers.connect import connector
from app.providers.connection import Connection
from app.retrieval.language import fold
from app.retrieval.models import OnnxReranker
from app.retrieval.retriever import Retriever, RetrieverOptions
from evals.dataset import EvalLibrary, Question, normalize


@dataclass(frozen=True, slots=True)
class Judged:
    question: Question
    answer: Answer
    first_token: float
    seconds: float

    @property
    def has_facts(self) -> bool:
        text = fold(self.answer.text)
        facts = self.question.facts
        return self.answer.found and all(any(_says(text, fold(f)) for f in g) for g in facts)

    @property
    def cites_evidence(self) -> bool:
        evidence = normalize(self.question.evidence)
        return any(evidence in normalize(c.passage.text) for c in self.answer.citations)


def _says(text: str, fact: str) -> bool:
    """A figure has to be there whole: the 5 of 15 or of 5,2 is another one."""
    if not fact[:1].isdigit():
        return fact in text
    return re.search(rf"(?<!\d)(?<!\d[.,:]){re.escape(fact)}(?!\d|[.,:]\d)", text) is not None


def build_answerer(library: EvalLibrary, settings: Settings) -> Answerer:
    options = RetrieverOptions(
        settings.search_candidates, settings.top_k_results, settings.min_relevance
    )
    reranker = OnnxReranker() if settings.enable_reranking else None
    retriever = Retriever(library.store, library.embedder, reranker, library.signature, options)
    return Answerer(retriever, web=None)


def local_writer(settings: Settings) -> Writer:
    ollama = next(provider for provider in CATALOG if provider.family == "ollama")
    connection = Connection(ollama, settings.ollama_base_url, settings.llm_model)
    return Writer(connection.responder, connector(settings)(connection))


async def run_answers(
    answerer: Answerer, writer: Writer, questions: list[Question]
) -> list[Judged]:
    judged = []
    for question in questions:
        history = [Turn("user", text) for text in question.history]
        start = time.perf_counter()
        first: float | None = None
        async for event in answerer.stream(question.question, writer, history):
            if isinstance(event, str) and first is None:
                first = time.perf_counter() - start
            if isinstance(event, Answer):
                seconds = time.perf_counter() - start
                judged.append(Judged(question, event, first or seconds, seconds))
    return judged


def answers_report(judged: list[Judged]) -> str:
    known = [j for j in judged if j.question.is_answerable]
    absent = [j for j in judged if not j.question.is_answerable]
    first = sorted(j.first_token for j in judged)
    rows = [
        ("con respuesta: da el dato", [j.has_facts for j in known]),
        ("con respuesta: cita algún fragmento", [bool(j.answer.citations) for j in known]),
        ("con respuesta: cita el fragmento correcto", [j.cites_evidence for j in known]),
        ("con respuesta: dice que no está, y está", [not j.answer.found for j in known]),
        ("sin respuesta: dice que no está", [not j.answer.found for j in absent]),
        ("todas: cifras que no salen en las fuentes", [bool(j.answer.unsupported) for j in judged]),
    ]
    lines = [f"{name:44}{sum(hits):4} de {len(hits)}" for name, hits in rows if hits]
    lines.append(f"{'primera palabra, mediana':44}{first[len(first) // 2]:7.2f} s")
    return "\n".join(lines)
