"""Tables. The diagram and the reasons are in ``docs/arquitectura.md``."""

from datetime import datetime
from enum import StrEnum
from typing import Any

import numpy as np
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.db.types import UtcDateTime, Vector, utcnow


class Base(DeclarativeBase):
    pass


class VersionStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class MessageStatus(StrEnum):
    COMPLETE = "complete"
    STOPPED = "stopped"


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        order_by="DocumentVersion.number",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "number"),
        CheckConstraint(_one_of("status", VersionStatus), name="status"),
        Index(
            "uq_document_versions_current",
            "document_id",
            unique=True,
            sqlite_where=text("is_current"),
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    number: Mapped[int]
    # The one that answers questions; the mark moves only when the next version is ready
    is_current: Mapped[bool] = mapped_column(default=False)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    pages: Mapped[int | None]
    chunk_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(12), default=VersionStatus.QUEUED, index=True)
    error: Mapped[str | None] = mapped_column(Text)
    # Embedding model and chunking that produced the chunks; if it changes, they are rebuilt
    index_signature: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    indexed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    document: Mapped[Document] = relationship(back_populates="versions")


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (UniqueConstraint("version_id", "ordinal"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"))
    ordinal: Mapped[int]
    page: Mapped[int | None]
    page_end: Mapped[int | None]
    section: Mapped[str] = mapped_column(Text, default="")
    text: Mapped[str] = mapped_column(Text)
    # Hash of what was embedded: the next version reuses the vector when it matches
    fingerprint: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[np.ndarray | None] = mapped_column(Vector)

    version: Mapped[DocumentVersion] = relationship()


class ChatSession(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String(120), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow, index=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_session_id_id", "session_id", "id"),
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
        CheckConstraint(_one_of("status", MessageStatus), name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.session_id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(12), default=MessageStatus.COMPLETE, server_default=MessageStatus.COMPLETE
    )
    details: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)

    citations: Mapped[list["Citation"]] = relationship(
        order_by="Citation.number", cascade="all, delete-orphan", passive_deletes=True
    )


class ProviderSettings(Base):
    """What the user decided about a provider. Its key is in the keychain, never here."""

    __tablename__ = "provider_settings"

    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    # None is the usual one
    base_url: Mapped[str | None] = mapped_column(String(500))
    # Who the user lets receive the questions. If the provider sends to another, it is asked again
    accepted_receiver: Mapped[str | None] = mapped_column(String(255))
    accepted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Citation(Base):
    """Points at the chunk instead of copying it, so deleting a document leaves no copies."""

    __tablename__ = "citations"

    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), index=True
    )
    # Character range of the supporting sentence inside the chunk
    quote_start: Mapped[int | None]
    quote_end: Mapped[int | None]

    chunk: Mapped[Chunk | None] = relationship()
