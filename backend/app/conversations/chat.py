"""A question inside a conversation: recall, answer and save, also when the user stops it."""

import logging
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import asdict
from typing import Any

from fastapi.concurrency import run_in_threadpool

from app.answering.llm import Responder, Usage, Writer
from app.answering.service import Answer, Answerer, Mode, Sources, check
from app.conversations.store import ConversationStore, Exchange
from app.db.models import MessageStatus

logger = logging.getLogger(__name__)


class Chat:
    def __init__(self, answerer: Answerer, store: ConversationStore, history: int, enabled: bool):
        self._answerer = answerer
        self._store = store
        self._history = history
        self._enabled = enabled

    async def stream(
        self, question: str, session_id: str, mode: Mode, writer: Writer
    ) -> AsyncGenerator[Sources | str | Answer]:
        is_new = not await run_in_threadpool(self._store.exists, session_id)
        turns = await run_in_threadpool(self._store.recent_turns, session_id, self._history)
        sources, written = Sources(), ""
        finished = False
        try:
            async with aclosing(self._answerer.stream(question, writer, turns, mode)) as events:
                async for event in events:
                    if isinstance(event, Sources):
                        sources = event
                    elif isinstance(event, str):
                        written += event
                    else:
                        finished = True
                        exchange = _exchange(question, event, mode, MessageStatus.COMPLETE)
                        await run_in_threadpool(self._save, session_id, exchange, is_new)
                    yield event
        finally:
            # Closing the connection is how the user stops the answer: what was written is kept.
            # Not awaited because the task is already being cancelled here
            if written.strip() and not finished:
                partial = check(written, sources)
                exchange = _exchange(question, partial, mode, MessageStatus.STOPPED)
                self._save(session_id, exchange, is_new)

    async def ask(self, question: str, session_id: str, mode: Mode, writer: Writer) -> Answer:
        async for event in self.stream(question, session_id, mode, writer):
            if isinstance(event, Answer):
                return event
        raise RuntimeError("The stream ended without an answer")

    def _save(self, session_id: str, exchange: Exchange, is_new: bool) -> None:
        if self._enabled:
            self._store.add(session_id, exchange, is_new=is_new)


def _optional(value: Responder | Usage | None) -> dict[str, Any] | None:
    return asdict(value) if value else None


def _exchange(question: str, answer: Answer, mode: Mode, status: MessageStatus) -> Exchange:
    first_web = len(answer.sources.passages) + 1
    details = {
        "mode": mode,
        "found": answer.found,
        "unsupported": answer.unsupported,
        "answered_by": _optional(answer.sources.responder),
        "usage": _optional(answer.usage),
        "web_results": [
            {"number": number, **asdict(result)}
            for number, result in enumerate(answer.sources.web_results, first_web)
        ],
    }
    return Exchange(question, answer.text, status, answer.citations, details)
