"""A question inside a conversation: recall, answer and save, also when the user stops it."""

import logging
from collections.abc import AsyncIterator
from dataclasses import asdict

from fastapi.concurrency import run_in_threadpool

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
        self, question: str, session_id: str, mode: Mode
    ) -> AsyncIterator[Sources | str | Answer]:
        turns = await run_in_threadpool(self._store.recent_turns, session_id, self._history)
        sources, written = Sources(), ""
        finished = False
        try:
            async for event in self._answerer.stream(question, turns, mode):
                if isinstance(event, Sources):
                    sources = event
                elif isinstance(event, str):
                    written += event
                else:
                    finished = True
                    await run_in_threadpool(
                        self._save, session_id, question, event, mode, MessageStatus.COMPLETE
                    )
                yield event
        finally:
            # Closing the connection is how the user stops the answer: what was written is kept.
            # Not awaited because the task is already being cancelled here
            if written.strip() and not finished:
                partial = check(written, question, sources)
                self._save(session_id, question, partial, mode, MessageStatus.STOPPED)

    async def ask(self, question: str, session_id: str, mode: Mode) -> Answer:
        async for event in self.stream(question, session_id, mode):
            if isinstance(event, Answer):
                return event
        raise RuntimeError("The stream ended without an answer")

    def _save(
        self, session_id: str, question: str, answer: Answer, mode: Mode, status: MessageStatus
    ) -> None:
        if not self._enabled:
            return
        details = {
            "mode": mode,
            "found": answer.found,
            "unsupported": answer.unsupported,
            "web_results": [
                {"number": number, **asdict(result)}
                for number, result in enumerate(
                    answer.sources.web_results, len(answer.sources.passages) + 1
                )
            ],
        }
        exchange = Exchange(question, answer.text, status, answer.citations, details)
        self._store.add(session_id, exchange)
