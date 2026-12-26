"""What the search needs from the database."""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import select

from app.db.database import Database
from app.db.models import Chunk, Document, DocumentVersion
from app.retrieval.context import in_context
from app.retrieval.index import Segment, SegmentKey


@dataclass(frozen=True, slots=True)
class Passage:
    """A chunk with what it takes to cite it."""

    chunk_id: int
    document_id: str
    filename: str
    version: int
    section: str
    page: int | None
    page_end: int | None
    text: str
    relevance: float = 0.0

    @property
    def in_context(self) -> str:
        return in_context(self.filename, self.section, self.text)


class PassageStore:
    def __init__(self, database: Database):
        self._database = database

    def current_versions(self, signature: str) -> list[SegmentKey]:
        """Versions that answer, except those still waiting to be indexed with the new settings."""
        query = select(DocumentVersion.id, DocumentVersion.indexed_at).where(
            DocumentVersion.is_current, DocumentVersion.index_signature == signature
        )
        with self._database.session() as session:
            return [(version_id, at) for version_id, at in session.execute(query) if at]

    def load_segment(self, version_id: int) -> Segment | None:
        """None if the version stopped answering before it could be read."""
        query = (
            select(Chunk.id, Chunk.section, Chunk.text, Chunk.embedding, Document.filename)
            .join(Chunk.version)
            .join(DocumentVersion.document)
            .where(Chunk.version_id == version_id, DocumentVersion.is_current)
            .order_by(Chunk.ordinal)
        )
        with self._database.session() as session:
            rows = session.execute(query).all()
        if not rows:
            return None
        return Segment.build(
            [row.id for row in rows],
            [in_context(row.filename, row.section, row.text) for row in rows],
            np.array([row.embedding for row in rows], dtype=np.float32),
        )

    def passages(self, chunk_ids: list[int]) -> dict[int, Passage]:
        query = (
            select(Chunk, DocumentVersion.number, Document.id, Document.filename)
            .join(Chunk.version)
            .join(DocumentVersion.document)
            .where(Chunk.id.in_(chunk_ids))
        )
        with self._database.session() as session:
            return {
                chunk.id: Passage(
                    chunk_id=chunk.id,
                    document_id=document_id,
                    filename=filename,
                    version=number,
                    section=chunk.section,
                    page=chunk.page,
                    page_end=chunk.page_end,
                    text=chunk.text,
                )
                for chunk, number, document_id, filename in session.execute(query)
            }
