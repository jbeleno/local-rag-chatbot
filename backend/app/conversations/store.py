"""Saved conversations: sessions, messages and the passages each answer cites."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.answering.citations import Citation
from app.answering.llm import Turn
from app.db.database import Database
from app.db.models import ChatSession, Chunk, DocumentVersion, Message, MessageStatus
from app.db.models import Citation as CitationRow
from app.db.types import utcnow

_TITLE_LENGTH = 80


@dataclass(frozen=True, slots=True)
class SessionSummary:
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int


@dataclass(frozen=True, slots=True)
class Exchange:
    """A question with its answer, complete or stopped halfway."""

    question: str
    answer: str
    status: MessageStatus = MessageStatus.COMPLETE
    citations: Sequence[Citation] = ()
    details: dict[str, Any] | None = None


class ConversationStore:
    def __init__(self, database: Database):
        self._database = database

    def exists(self, session_id: str) -> bool:
        with self._database.session() as session:
            return session.get(ChatSession, session_id) is not None

    def add(self, session_id: str, exchange: Exchange, *, is_new: bool = True) -> int | None:
        """Save the question and its answer together. Returns the id of the answer.

        A conversation that is not new and is no longer there was deleted: nothing is saved.
        """
        try:
            return self._add(session_id, exchange, is_new)
        except IntegrityError:
            # Another first question created the conversation at the same time: now it is there
            return self._add(session_id, exchange, is_new)

    def _add(self, session_id: str, exchange: Exchange, is_new: bool) -> int | None:
        with self._database.session() as session:
            chat = session.get(ChatSession, session_id)
            if chat is None:
                if not is_new:
                    return None
                title = " ".join(exchange.question.split())[:_TITLE_LENGTH]
                chat = ChatSession(session_id=session_id, title=title)
                session.add(chat)
                session.flush()
            chat.updated_at = utcnow()
            session.add(Message(session_id=session_id, role="user", content=exchange.question))
            session.flush()
            answer = Message(
                session_id=session_id,
                role="assistant",
                content=exchange.answer,
                status=exchange.status,
                details=exchange.details,
                citations=_citation_rows(session, exchange.citations),
            )
            session.add(answer)
            session.flush()
            return answer.id

    def messages(self, session_id: str) -> list[Message]:
        """The whole conversation, oldest first, with its citations loaded."""
        query = (
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.id)
            .options(
                selectinload(Message.citations)
                .joinedload(CitationRow.chunk)
                .options(joinedload(Chunk.version).joinedload(DocumentVersion.document))
            )
        )
        with self._database.session() as session:
            return list(session.scalars(query))

    def recent_turns(self, session_id: str, limit: int) -> list[Turn]:
        """What the model needs to follow the conversation."""
        query = (
            select(Message.role, Message.content)
            .where(Message.session_id == session_id)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        with self._database.session() as session:
            rows = session.execute(query).all()
        return [
            Turn("user" if role == "user" else "assistant", content)
            for role, content in reversed(rows)
        ]

    def sessions(self, limit: int) -> list[SessionSummary]:
        count = func.count(Message.id)
        query = (
            select(ChatSession, count)
            .outerjoin(Message, Message.session_id == ChatSession.session_id)
            .group_by(ChatSession.session_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
        )
        with self._database.session() as session:
            return [
                SessionSummary(s.session_id, s.title, s.created_at, s.updated_at, messages)
                for s, messages in session.execute(query)
            ]

    def delete(self, session_id: str) -> None:
        with self._database.session() as session:
            session.execute(delete(ChatSession).where(ChatSession.session_id == session_id))
        self._database.erase_deleted()

    def delete_empty(self) -> int:
        with self._database.session() as session:
            empty = ~select(Message.id).where(Message.session_id == ChatSession.session_id).exists()
            ids = list(session.scalars(select(ChatSession.session_id).where(empty)))
            session.execute(delete(ChatSession).where(ChatSession.session_id.in_(ids)))
        return len(ids)


def _citation_rows(session: Session, citations: Sequence[Citation]) -> list[CitationRow]:
    """A document deleted while the model was writing leaves its citation without a chunk."""
    wanted = [c.passage.chunk_id for c in citations]
    alive = set(session.scalars(select(Chunk.id).where(Chunk.id.in_(wanted))))
    return [
        CitationRow(
            number=c.number,
            chunk_id=c.passage.chunk_id if c.passage.chunk_id in alive else None,
            quote_start=c.start,
            quote_end=c.end,
        )
        for c in citations
    ]
