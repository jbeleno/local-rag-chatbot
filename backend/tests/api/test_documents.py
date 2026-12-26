"""Document endpoints."""

import pytest

from evals import CORPUS
from tests.api.helpers import upload, upload_and_wait


def test_upload_ask_and_delete(client):
    response = upload(client, "notes.txt", "La capital de Francia es París.".encode())
    assert response.status_code == 201
    assert response.json()["status"] == "processing"

    document = upload_and_wait(client, "notes.txt", "La capital de Francia es París.".encode())
    assert document["filename"] == "notes.txt"
    assert document["file_size"] > 0
    assert client.get("/api/documents/list").json()["documents"] == [document]

    for path in ("/api/chat/query", "/api/chat/query-docs"):
        body = client.post(path, json={"query": "¿Cuál es la capital de Francia?"}).json()
        assert body["sources"] == [document["id"]]
        assert "París" in body["relevant_chunks"][0]["content"]
        assert body["answer"].startswith("respuesta")

    assert client.delete(f"/api/documents/{document['id']}").status_code == 200
    assert client.get("/api/documents/list").json()["total"] == 0


def test_the_same_file_twice_is_unchanged(client):
    document = upload_and_wait(client, "a.txt", b"hola")
    again = upload(client, "a.txt", b"hola").json()
    assert (again["status"], again["document_id"]) == ("unchanged", document["id"])


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("test.exe", b"binary", 400, "unsupported_type"),
        ("old.doc", b"binary", 400, "legacy_word"),
        ("empty.txt", b"", 400, "empty"),
        ("program.pdf", b"MZ\x90\x00", 400, "wrong_content"),
        ("big.txt", b"a" * (1024 * 1024 + 1), 413, "too_large"),
    ],
)
def test_bad_files_are_rejected(client, name, content, status, code):
    response = upload(client, name, content)
    assert (response.status_code, response.json()["error"]) == (status, code)
    assert client.get("/api/documents/list").json()["total"] == 0


def test_a_file_that_cannot_be_read_says_why(client):
    document = upload_and_wait(client, "scan.pdf", b"%PDF-1.7 broken")
    assert (document["status"], document["error"]) == ("failed", "corrupt")


def test_a_citation_can_be_read_in_its_place(client):
    data = (CORPUS / "contrato-arrendamiento.pdf").read_bytes()
    document = upload_and_wait(client, "contrato.pdf", data)
    assert document["pages"] == 3

    text = client.get(f"/api/documents/{document['id']}/text").json()
    assert text["version"] == 1
    assert [c["ordinal"] for c in text["chunks"]] == list(range(document["chunks_count"]))
    assert text["chunks"][-1]["page"] == 3

    original = client.get(f"/api/documents/{document['id']}/file")
    assert original.content == data
    assert original.headers["content-type"] == "application/pdf"
    assert original.headers["content-disposition"].startswith("inline")


def test_markdown_is_served_as_plain_text(client):
    """Never as HTML: it would run with the permissions of the app."""
    document = upload_and_wait(client, "a.md", b"<script>alert(1)</script>")
    response = client.get(f"/api/documents/{document['id']}/file")
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["", "/text", "/file"])
def test_unknown_documents(client, path):
    response = client.get(f"/api/documents/nope{path}")
    assert (response.status_code, response.json()["error"]) == (404, "not_found")


def test_delete_unknown_document(client):
    assert client.delete("/api/documents/nope").status_code == 404
