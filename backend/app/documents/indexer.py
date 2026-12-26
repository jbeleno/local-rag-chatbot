"""Background indexing: one document at a time, resumed if the app stops halfway."""

import hashlib
import logging
import queue
import threading

import numpy as np
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from app.db.database import Database
from app.db.models import Chunk as ChunkRow
from app.db.models import Document, DocumentVersion, VersionStatus
from app.db.types import utcnow
from app.documents.chunking import Chunk, chunk_blocks
from app.documents.errors import DocumentError
from app.documents.extraction import extract
from app.documents.storage import FileStore
from app.documents.validation import file_extension
from app.retrieval.context import in_context
from app.retrieval.models import Embedder

logger = logging.getLogger(__name__)

_CHUNKER_VERSION = 2
_PROGRESS_STEP = 16


class Indexer:
    def __init__(self, database: Database, files: FileStore, embedder: Embedder, chunk_size: int):
        self._database = database
        self._files = files
        self._embedder = embedder
        self._chunk_size = chunk_size
        self._pending: queue.SimpleQueue[int | None] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._progress: dict[int, float] = {}
        self.signature = f"{embedder.signature}|{chunk_size}|{_CHUNKER_VERSION}"

    def start(self) -> None:
        """Pick up unfinished work and whatever was indexed with other settings."""
        unfinished = DocumentVersion.status.in_((VersionStatus.QUEUED, VersionStatus.PROCESSING))
        outdated = DocumentVersion.index_signature != self.signature
        query = select(DocumentVersion.id).where(
            or_(unfinished, and_(DocumentVersion.is_current, outdated))
        )
        with self._database.session() as session:
            for version_id in session.scalars(query.order_by(DocumentVersion.id)):
                self._pending.put(version_id)
        self._thread = threading.Thread(target=self._run, name="indexer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Leave after the document at hand; the rest stays queued in the database."""
        self._stopping.set()
        if self._thread:
            self._pending.put(None)
            self._thread.join(timeout=5)

    def enqueue(self, version_id: int) -> None:
        self._pending.put(version_id)

    def progress(self, version_id: int) -> float:
        return self._progress.get(version_id, 0.0)

    def _run(self) -> None:
        while (version_id := self._pending.get()) is not None and not self._stopping.is_set():
            try:
                self.index(version_id)
            except Exception:
                # Without this thread, every later upload would wait forever
                logger.exception("The result of version %s could not be saved", version_id)

    def index(self, version_id: int) -> None:
        """Chunk and embed one version, and make it the one that answers."""
        try:
            self._index(version_id)
        except DocumentError as error:
            self._fail(version_id, error.code)
        except Exception:
            logger.exception("Indexing version %s failed", version_id)
            self._fail(version_id, "internal")
        finally:
            self._progress.pop(version_id, None)

    def _index(self, version_id: int) -> None:
        with self._database.session() as session:
            _set_status(session, version_id, VersionStatus.PROCESSING)
            version = session.get(DocumentVersion, version_id)
            if version is None:
                return
            document_id, number = version.document_id, version.number
            filename = version.document.filename
        extension = file_extension(filename)
        data = self._files.path(document_id, number, extension).read_bytes()
        extracted = extract(extension, data)
        chunks = chunk_blocks(extracted.blocks, self._chunk_size)
        texts = [in_context(filename, chunk.section, chunk.text) for chunk in chunks]
        fingerprints = [self._fingerprint(text) for text in texts]
        vectors = self._embed(version_id, document_id, texts, fingerprints)
        self._publish(version_id, chunks, fingerprints, vectors, extracted.pages)

    def _fingerprint(self, text: str) -> str:
        return hashlib.sha256(f"{self._embedder.signature}\n{text}".encode()).hexdigest()

    def _embed(
        self, version_id: int, document_id: str, texts: list[str], fingerprints: list[str]
    ) -> list[np.ndarray]:
        """Embed only the chunks that the previous version did not have."""
        known = self._known_vectors(document_id)
        missing = [i for i, key in enumerate(fingerprints) if key not in known]
        for start in range(0, len(missing), _PROGRESS_STEP):
            batch = missing[start : start + _PROGRESS_STEP]
            vectors = self._embedder.embed_passages([texts[i] for i in batch])
            known.update(zip((fingerprints[i] for i in batch), vectors, strict=True))
            self._progress[version_id] = (start + len(batch)) / len(missing)
        logger.info("Version %s: %d chunks, %d embedded", version_id, len(texts), len(missing))
        return [known[key] for key in fingerprints]

    def _known_vectors(self, document_id: str) -> dict[str, np.ndarray]:
        query = (
            select(ChunkRow.fingerprint, ChunkRow.embedding)
            .join(DocumentVersion)
            .where(DocumentVersion.document_id == document_id, DocumentVersion.is_current)
        )
        with self._database.session() as session:
            return {key: vector for key, vector in session.execute(query) if vector is not None}

    def _publish(
        self,
        version_id: int,
        chunks: list[Chunk],
        fingerprints: list[str],
        vectors: list[np.ndarray],
        pages: int | None,
    ) -> None:
        """Store the chunks and move the ``is_current`` mark in a single transaction."""
        with self._database.session() as session:
            version = session.get(DocumentVersion, version_id)
            if version is None or session.get(Document, version.document_id) is None:
                return
            siblings = DocumentVersion.document_id == version.document_id
            session.execute(update(DocumentVersion).where(siblings).values(is_current=False))
            old = select(DocumentVersion.id).where(siblings, DocumentVersion.id != version_id)
            session.execute(
                update(ChunkRow).where(ChunkRow.version_id.in_(old)).values(embedding=None)
            )
            session.execute(delete(ChunkRow).where(ChunkRow.version_id == version_id))
            session.add_all(
                ChunkRow(
                    version_id=version_id,
                    ordinal=chunk.ordinal,
                    page=chunk.page,
                    page_end=chunk.page_end,
                    section=chunk.section,
                    text=chunk.text,
                    fingerprint=key,
                    embedding=vector,
                )
                for chunk, key, vector in zip(chunks, fingerprints, vectors, strict=True)
            )
            version.is_current = True
            version.status = VersionStatus.READY
            version.error = None
            version.pages = pages
            version.chunk_count = len(chunks)
            version.index_signature = self.signature
            version.indexed_at = utcnow()

    def _fail(self, version_id: int, code: str) -> None:
        with self._database.session() as session:
            _set_status(session, version_id, VersionStatus.FAILED, code)


def _set_status(
    session: Session, version_id: int, status: VersionStatus, error: str | None = None
) -> None:
    """In one statement: the document may be deleted at any moment, and then nothing happens."""
    row = update(DocumentVersion).where(DocumentVersion.id == version_id)
    session.execute(row.values(status=status, error=error))
