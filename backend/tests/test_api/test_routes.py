"""Document and query endpoints."""
import io

import pytest


def upload(client, name, content):
    return client.post("/api/documents/upload", files={"file": (name, io.BytesIO(content))})


def test_health_and_root(client):
    health = client.get("/health").json()
    assert health["status"] == "healthy"
    assert health["web_search"]["duckduckgo"]["status"] == "available"
    assert "endpoints" in client.get("/").json()


def test_upload_query_delete_round_trip(client):
    response = upload(client, "notes.txt", "La capital de Francia es París.".encode())
    assert response.status_code == 201
    assert response.json()["status"] == "processing"

    [document] = client.get("/api/documents/list").json()["documents"]
    assert document["filename"] == "notes.txt"
    assert document["file_size"] > 0

    for path in ("/api/chat/query", "/api/chat/query-docs"):
        body = client.post(path, json={"query": "¿Cuál es la capital de Francia?"}).json()
        assert body["sources"] == [document["id"]]
        assert "París" in body["relevant_chunks"][0]["content"]
        assert body["answer"].startswith("respuesta")

    assert client.delete(f"/api/documents/{document['id']}").status_code == 200
    assert client.get("/api/documents/list").json()["total"] == 0


def test_query_hybrid_returns_web_sources(client):
    body = client.post("/api/chat/query-hybrid", json={"query": "precio actual del café"}).json()
    assert body["sources_web"] == ["https://example.org"]
    assert body["web_results"][0]["title"] == "Resultado"


def test_query_without_documents(client):
    body = client.post("/api/chat/query-docs", json={"query": "¿Qué es Python?"}).json()
    assert body["sources"] == []
    assert "No hay documentos" in body["answer"]


def test_json_body_without_content_type_is_accepted(client):
    response = client.post("/api/chat/query-docs", content=b'{"query": "hola"}')
    assert response.status_code == 200


@pytest.mark.parametrize("query", ["", "   "])
def test_blank_query_is_rejected(client, query):
    assert client.post("/api/chat/query", json={"query": query}).status_code == 422


@pytest.mark.parametrize(
    "name, content, message",
    [
        ("test.exe", b"binary", "not allowed"),
        ("old.doc", b"binary", "Save the file as .docx"),
        ("empty.txt", b"", "empty"),
    ],
)
def test_upload_rejects_bad_files(client, name, content, message):
    response = upload(client, name, content)
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_delete_unknown_document(client):
    assert client.delete("/api/documents/nope").status_code == 404
