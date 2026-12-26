"""One question, one answer: search, ask the model and check what it said."""

import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field, replace
from typing import Literal

from app.answering.citations import Citation, best_quote, cite, split_sentences
from app.answering.figures import unsupported_figures
from app.answering.llm import ModelError, Responder, Turn, Usage, Writer
from app.answering.prompts import TEXTS, build_turns, may_say_not_found, says_not_found
from app.answering.web_search import WebResult, WebSearch
from app.retrieval.language import Language, detect_language
from app.retrieval.retriever import Retriever
from app.retrieval.store import Passage

Mode = Literal["docs", "hybrid"]


@dataclass(frozen=True, slots=True)
class Sources:
    """What the model is about to read."""

    passages: list[Passage] = field(default_factory=list)
    web_results: list[WebResult] = field(default_factory=list)
    # Who is going to read it. None when there is nothing to read, and no model is asked
    responder: Responder | None = None


@dataclass(frozen=True, slots=True)
class Answer:
    text: str
    sources: Sources
    citations: list[Citation] = field(default_factory=list)
    # False when the documents do not contain the answer
    found: bool = True
    # Figures that appear in the answer and in no source
    unsupported: list[str] = field(default_factory=list)
    usage: Usage | None = None


class Answerer:
    """The search is always local; only the writer changes."""

    def __init__(self, retriever: Retriever, web: WebSearch | None):
        self._retriever = retriever
        self._web = web

    async def stream(
        self, question: str, writer: Writer, history: Sequence[Turn] = (), mode: Mode = "docs"
    ) -> AsyncGenerator[Sources | str | Answer]:
        """Yield the sources, then the text as it is written, then the checked answer."""
        previous = next((t.content for t in reversed(history) if t.role == "user"), None)
        language = detect_language(question, default=_language_of(previous))
        texts = TEXTS[language]
        hybrid = mode == "hybrid"
        found, web_results = await asyncio.gather(
            asyncio.to_thread(self._retriever.search, question, previous),
            self._search_web(question) if hybrid else _nothing(),
        )
        passages = found.passages if found.is_relevant or not hybrid else []
        needs_writer = hybrid or found.is_relevant
        sources = Sources(passages, web_results, writer.responder if needs_writer else None)
        yield sources
        if not needs_writer:
            text = texts.no_documents if found.library_is_empty else texts.not_found
            yield text
            yield Answer(text, sources, found=False)
            return
        # Small models overlook an answer among several passages: before saying that it is not
        # there, the best one is read alone
        looks = [passages] if hybrid or len(passages) == 1 else [passages, passages[:1]]
        usage: Usage | None = None
        for look in looks:
            turns = build_turns(question, look, web_results, history, language, hybrid=hybrid)
            written, is_held = "", not hybrid
            # Closing it is what stops the provider, and its bill, when the user stops the answer
            async with aclosing(writer.model.stream(turns)) as parts:
                async for part in parts:
                    if isinstance(part, Usage):
                        usage = usage + part if usage else part
                        continue
                    written += part
                    if is_held and may_say_not_found(written):
                        continue
                    yield written if is_held else part
                    is_held = False
            if not written.strip():
                raise ModelError("empty_answer", "The model finished without writing an answer")
            answer = check(written, sources)
            if answer.found or not is_held:
                break
        if is_held:
            yield written
        yield replace(answer, usage=usage)

    async def ask(
        self, question: str, writer: Writer, history: Sequence[Turn] = (), mode: Mode = "docs"
    ) -> Answer:
        async for event in self.stream(question, writer, history, mode):
            if isinstance(event, Answer):
                return event
        raise RuntimeError("The stream ended without an answer")

    async def _search_web(self, question: str) -> list[WebResult]:
        return await self._web.search(question) if self._web else []


def check(written: str, sources: Sources) -> Answer:
    passages = sources.passages
    read = [p.in_context for p in passages]
    read += [f"{r.title} {r.snippet}" for r in sources.web_results]
    if _gives_up(written, read):
        return Answer(written.strip(), sources, found=False)
    text, claims = cite(written, read)
    citations = [
        Citation(number, passage, *best_quote(claims[number], passage.text))
        for number, passage in enumerate(passages, start=1)
        if number in claims
    ]
    return Answer(text, sources, citations, unsupported=unsupported_figures(written, read))


def _gives_up(written: str, read: Sequence[str]) -> bool:
    """The agreed sentence closes the answer, or opens it and nothing after it has a source."""
    sentences = [written[start:end] for start, end in split_sentences(written)]
    if not sentences or says_not_found(sentences[-1]):
        return bool(sentences)
    return says_not_found(sentences[0]) and not cite(" ".join(sentences[1:]), read)[1]


def _language_of(text: str | None) -> Language:
    return detect_language(text) if text else "es"


async def _nothing() -> list[WebResult]:
    return []
