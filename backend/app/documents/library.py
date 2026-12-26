"""The user's documents: add, list, read and delete."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.database import Database
from app.db.models import Chunk, Document, DocumentVersion, VersionStatus
from app.db.types import utcnow
from app.documents.storage import FileStore
from app.documents.validation import file_extension


@dataclass(frozen=True, slots=True)
class DocumentSummary:
    """A document as the user sees it: what answers now and how the last upload went."""

    id: str
    filename: str
    uploaded_at: datetime
    version: int
    status: str
    error: str | None
    pages: int | None
    chunk_count: int
    size_bytes: int
    latest_version_id: int


@dataclass(frozen=True, slots=True)
class Added:
    document_id: str
    version_id: int
    version: int
    needs_indexing: bool


class Library:
    def __init__(self, database: Database, files: FileStore):
        self._database = database
        self._files = files

    def add(self, filename: str, data: bytes, uploaded_at: datetime | None = None) -> Added:
        """A known name with new content becomes its next version; the same content is a no-op."""
        try:
            return self._add(filename, data, uploaded_at or utcnow())
        except IntegrityError:
            # Another upload took the same name or number first: now it is there to be found
            return self._add(filename, data, uploaded_at or utcnow())

    def _add(self, filename: str, data: bytes, uploaded_at: datetime) -> Added:
        digest = hashlib.sha256(data).hexdigest()
        with self._database.session() as session:
            document = session.scalar(select(Document).where(Document.filename == filename))
            latest = document.versions[-1] if document and document.versions else None
            if document and latest and latest.sha256 == digest:
                retry = latest.status == VersionStatus.FAILED
                if retry:
                    latest.status, latest.error = VersionStatus.QUEUED, None
                return Added(document.id, latest.id, latest.number, needs_indexing=retry)
            if document is None:
                document = Document(id=str(uuid.uuid4()), filename=filename, created_at=uploaded_at)
                session.add(document)
            version = DocumentVersion(
                document=document,
                number=latest.number + 1 if latest else 1,
                sha256=digest,
                size_bytes=len(data),
                created_at=uploaded_at,
            )
            session.add(version)
            session.flush()
            self._files.save(document.id, version.number, file_extension(filename), data)
            return Added(document.id, version.id, version.number, needs_indexing=True)

    def summaries(self) -> list[DocumentSummary]:
        query = select(Document).options(selectinload(Document.versions))
        with self._database.session() as session:
            documents = [_summary(d) for d in session.scalars(query) if d.versions]
        return sorted(documents, key=lambda d: d.uploaded_at, reverse=True)

    def get(self, document_id: str) -> DocumentSummary | None:
        with self._database.session() as session:
            document = session.get(Document, document_id)
            return _summary(document) if document and document.versions else None

    def chunks(self, document_id: str, number: int | None = None) -> tuple[int, list[Chunk]] | None:
        """Version number and its chunks in reading order; by default, of the current version."""
        with self._database.session() as session:
            version = _find_version(session, document_id, number)
            if version is None:
                return None
            query = select(Chunk).where(Chunk.version_id == version.id).order_by(Chunk.ordinal)
            return version.number, list(session.scalars(query))

    def original(self, document_id: str, number: int | None = None) -> tuple[Path, str] | None:
        """Path of the stored file and the name it was uploaded with."""
        with self._database.session() as session:
            version = _find_version(session, document_id, number)
            if version is None:
                return None
            filename = version.document.filename
        path = self._files.path(document_id, version.number, file_extension(filename))
        return (path, filename) if path.is_file() else None

    def delete(self, document_id: str) -> int | None:
        """Remove every version, chunk and file. Returns the chunks removed, or None.

        The files go first: if one cannot be deleted, the document stays in the list to try again.
        """
        with self._database.session() as session:
            document = session.get(Document, document_id)
            if document is None:
                return None
            self._files.delete(document_id)
            removed = sum(version.chunk_count for version in document.versions)
            session.delete(document)
        self._database.erase_deleted()
        return removed


def _find_version(session: Session, document_id: str, number: int | None) -> DocumentVersion | None:
    query = select(DocumentVersion).where(DocumentVersion.document_id == document_id)
    condition = DocumentVersion.is_current if number is None else DocumentVersion.number == number
    return session.scalar(query.where(condition))


def _summary(document: Document) -> DocumentSummary:
    latest = document.versions[-1]
    shown = next((v for v in document.versions if v.is_current), latest)
    return DocumentSummary(
        id=document.id,
        filename=document.filename,
        uploaded_at=latest.created_at,
        version=shown.number,
        status=latest.status,
        error=latest.error,
        pages=shown.pages,
        chunk_count=shown.chunk_count,
        size_bytes=shown.size_bytes,
        latest_version_id=latest.id,
    )
