"""Documents of version 1, kept in ChromaDB."""

import sqlite3

import pytest

from app.db.models import Document
from app.legacy import import_legacy_documents


@pytest.fixture
def old_data(settings):
    settings.chroma_persist_dir.mkdir()
    settings.documents_dir.mkdir()
    rows = [
        ("id-2", "piso.txt", "2026-02-01T12:00:00", "La fianza son tres meses."),
        ("id-1", "piso.txt", "2026-01-01", "La fianza son dos meses."),
        ("id-3", "perdido.txt", "2026-01-01", None),
    ]
    connection = sqlite3.connect(settings.chroma_persist_dir / "chroma.sqlite3")
    connection.execute("CREATE TABLE embedding_metadata (id INTEGER, key TEXT, string_value TEXT)")
    for number, (document_id, name, date, text) in enumerate(rows):
        for key, value in (("document_id", document_id), ("filename", name), ("uploaded_at", date)):
            connection.execute(
                "INSERT INTO embedding_metadata VALUES (?, ?, ?)", (number, key, value)
            )
        if text:
            (settings.documents_dir / f"{document_id}.txt").write_text(text, "utf-8")
    connection.commit()
    connection.close()


def test_old_documents_are_imported_once(old_data, settings, client, services):
    [document] = services.library.summaries()
    assert document.filename == "piso.txt"
    assert document.uploaded_at.date().isoformat() == "2026-02-01"
    with services.database.session() as session:
        assert len(session.get_one(Document, document.id).versions) == 2
    services.library.delete(document.id)
    again = import_legacy_documents(
        services.library, settings.documents_dir, settings.chroma_persist_dir
    )
    assert again == 0


def test_an_unreadable_index_does_not_stop_the_app(settings, services):
    settings.chroma_persist_dir.mkdir()
    (settings.chroma_persist_dir / "chroma.sqlite3").write_bytes(b"not a database" * 100)
    imported = import_legacy_documents(
        services.library, settings.documents_dir, settings.chroma_persist_dir
    )
    assert imported == 0
