"""Brings in the documents of version 1, which kept them in ChromaDB."""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from app.documents.library import Library
from app.documents.validation import clean_filename

logger = logging.getLogger(__name__)


def import_legacy_documents(library: Library, documents_dir: Path, chroma_dir: Path) -> int:
    """Queue the originals of version 1 for indexing. Returns how many it brought in.

    Each original is removed from its old place once imported, so it never runs twice.
    """
    index = chroma_dir / "chroma.sqlite3"
    if not index.is_file():
        return 0
    originals = {path.stem: path for path in documents_dir.glob("*.*") if path.is_file()}
    imported = 0
    for document_id, filename, uploaded_at in _legacy_documents(index):
        path = originals.get(document_id)
        if path is None:
            continue
        library.add(clean_filename(filename), path.read_bytes(), uploaded_at)
        path.unlink()
        imported += 1
    if imported:
        logger.info("Imported %d documents from version 1", imported)
    logger.warning(
        "%s belongs to version 1 and still holds text of your documents. Delete it when you have "
        "checked that they are all in the list",
        chroma_dir,
    )
    return imported


def _legacy_documents(index: Path) -> list[tuple[str, str, datetime | None]]:
    """Id, name and date of each document, oldest first. Chroma itself is not needed."""
    query = """
        SELECT doc.string_value, name.string_value, min(date.string_value)
        FROM embedding_metadata doc
        JOIN embedding_metadata name ON name.id = doc.id AND name.key = 'filename'
        LEFT JOIN embedding_metadata date ON date.id = doc.id AND date.key = 'uploaded_at'
        WHERE doc.key = 'document_id'
        GROUP BY doc.string_value, name.string_value
        ORDER BY 3
    """
    try:
        with closing(sqlite3.connect(f"file:{index}?mode=ro", uri=True)) as connection:
            rows = connection.execute(query).fetchall()
    except sqlite3.Error as error:
        logger.warning("The index of version 1 cannot be read: %s", error)
        return []
    # astimezone: version 1 wrote some dates without their offset, in local time
    return [
        (document, name, datetime.fromisoformat(date).astimezone() if date else None)
        for document, name, date in rows
    ]
