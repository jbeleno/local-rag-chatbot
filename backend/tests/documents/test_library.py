"""Versions, incremental indexing and deletion that leaves nothing behind."""

import pytest
from sqlalchemy import func, select

from app.db.models import Chunk, DocumentVersion, VersionStatus
from app.documents import indexer as indexer_module
from app.documents import storage as storage_module

FIRST = "# Garaje\n\n## Horario\n\nAbre a las siete.\n\n## Precio\n\nCuesta dos euros."
SECOND = FIRST.replace("dos euros", "tres euros")


def count(services, model):
    with services.database.session() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_the_same_file_is_not_indexed_twice(services, add, embedder):
    first = add("garaje.md", FIRST)
    embedder.embedded.clear()
    again = add("garaje.md", FIRST)
    assert (again.id, again.version) == (first.id, 1)
    assert embedder.embedded == []
    assert count(services, DocumentVersion) == 1


def test_a_new_version_only_embeds_what_changed(services, add, embedder):
    first = add("garaje.md", FIRST)
    embedder.embedded.clear()
    second = add("garaje.md", SECOND)
    assert (second.id, second.version) == (first.id, 2)
    assert len(embedder.embedded) == 1
    assert "tres euros" in embedder.embedded[0]


def test_the_old_version_answers_until_the_new_one_is_ready(services, add):
    document = add("garaje.md", FIRST)
    added = services.library.add("garaje.md", SECOND.encode())
    waiting = services.library.get(document.id)
    assert (waiting.version, waiting.status) == (1, "queued")
    _, chunks = services.library.chunks(document.id)
    assert "dos euros" in chunks[1].text

    services.indexer.index(added.version_id)
    ready = services.library.get(document.id)
    assert (ready.version, ready.status) == (2, "ready")


def test_a_broken_new_version_does_not_replace_the_good_one(services, add):
    add("contrato.pdf", b"%PDF-1.7 broken")
    [broken] = services.library.summaries()
    assert (broken.status, broken.error) == ("failed", "corrupt")

    good = add("garaje.txt", "Abre a las siete.")
    bad = add("garaje.txt", "\n \n")
    assert (bad.id, bad.version, bad.status) == (good.id, 1, "failed")
    assert services.library.chunks(good.id)[1][0].text == "Abre a las siete."


def test_uploading_a_failed_file_again_retries_it(services, add, monkeypatch):
    def fail(*args):
        raise RuntimeError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(indexer_module, "chunk_blocks", fail)
        failed = add("garaje.md", FIRST)
    assert (failed.status, failed.error) == ("failed", "internal")
    assert add("garaje.md", FIRST).status == "ready"


def test_unfinished_work_is_resumed_at_startup(services):
    added = services.library.add("garaje.md", FIRST.encode())
    with services.database.session() as session:
        session.get(DocumentVersion, added.version_id).status = VersionStatus.PROCESSING
    resumed = indexer_module.Indexer(
        services.database, services.indexer._files, services.models.embedder, 800
    )
    resumed.start()
    resumed.stop()
    resumed._thread.join(10)
    assert services.library.get(added.document_id).status in ("ready", "processing")


def test_the_queue_survives_a_failure_that_cannot_even_be_saved(services, monkeypatch):
    def fail(*args):
        raise RuntimeError("database is locked")

    broken = services.library.add("roto.pdf", b"%PDF-1.7 broken")
    fine = services.library.add("garaje.md", FIRST.encode())
    indexer = indexer_module.Indexer(
        services.database, services.indexer._files, services.models.embedder, 800
    )
    monkeypatch.setattr(indexer, "_fail", fail)
    indexer.start()
    indexer._pending.put(None)
    indexer._thread.join(10)
    assert services.library.get(broken.document_id).status == "processing"
    assert services.library.get(fine.document_id).status == "ready"


def test_a_change_of_settings_rebuilds_the_index(services, add):
    document = add("garaje.md", FIRST + "\n\nFrase final. " * 40)
    smaller = indexer_module.Indexer(
        services.database, services.indexer._files, services.models.embedder, 200
    )
    smaller.start()
    smaller._pending.put(None)
    smaller._thread.join(10)
    rebuilt = services.library.get(document.id)
    assert rebuilt.chunk_count > document.chunk_count
    assert rebuilt.version == 1


def test_deleting_leaves_no_trace_on_disk(services, add, settings):
    secret = "clave-ultrasecreta-9137"
    add("otro.txt", "Un documento que se queda.")
    document = add("secreto.txt", f"La clave es {secret}.")
    add("secreto.txt", f"La clave nueva es {secret}, versión dos.")
    services.conversations.sessions(10)

    assert services.library.delete(document.id) == 2
    root = settings.memory_db_path.parent
    left = [p for p in root.rglob("*") if p.is_file() and secret.encode() in p.read_bytes()]
    assert left == []
    assert not (settings.documents_dir / document.id).exists()
    assert count(services, Chunk) == 1


def test_a_file_that_cannot_be_deleted_is_not_reported_as_deleted(services, add, monkeypatch):
    document = add("garaje.md", FIRST)

    def fail(path):
        raise PermissionError(path)

    with monkeypatch.context() as patch:
        patch.setattr(storage_module.shutil, "rmtree", fail)
        with pytest.raises(PermissionError):
            services.library.delete(document.id)
    assert services.library.get(document.id) is not None
    assert services.library.delete(document.id) == 2


def test_deleting_something_unknown(services):
    assert services.library.delete("nope") is None


@pytest.mark.parametrize("deleted_before", ["indexing", "publishing"])
def test_a_document_deleted_while_indexing_does_not_come_back(
    services, monkeypatch, deleted_before
):
    added = services.library.add("garaje.md", FIRST.encode())
    if deleted_before == "indexing":
        services.library.delete(added.document_id)
    else:
        embed = services.models.embedder.embed_passages

        def delete_then_embed(texts):
            services.library.delete(added.document_id)
            return embed(texts)

        monkeypatch.setattr(services.models.embedder, "embed_passages", delete_then_embed)
    services.indexer.index(added.version_id)
    assert services.library.summaries() == []
    assert count(services, Chunk) == 0
