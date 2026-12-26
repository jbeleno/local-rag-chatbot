"""Single questions and server information."""

import pytest


def test_health_and_index(client, model):
    model.model_status = "model_missing"
    health = client.get("/health").json()
    assert health["status"] == "healthy"
    assert health["llm_status"] == "model_missing"
    assert health["web_search"]["duckduckgo"]["status"] == "available"
    assert "endpoints" in client.get("/api").json()


def test_the_interface_is_served(client):
    response = client.get("/")
    assert response.headers["content-type"].startswith("text/html")


def test_hybrid_returns_its_web_sources(client):
    body = client.post("/api/chat/query-hybrid", json={"query": "precio actual del café"}).json()
    assert body["sources_web"] == ["https://example.org"]
    assert body["web_results"][0]["title"] == "Resultado"


def test_without_documents(client):
    body = client.post("/api/chat/query-docs", json={"query": "¿Qué es Python?"}).json()
    assert (body["sources"], body["found"]) == ([], False)
    assert "No hay documentos" in body["answer"]


def test_json_without_content_type_is_accepted(client):
    response = client.post("/api/chat/query-docs", content=b'{"query": "hola"}')
    assert response.status_code == 200


@pytest.mark.parametrize("query", ["", "   "])
def test_blank_questions_are_rejected(client, query):
    response = client.post("/api/chat/query", json={"query": query})
    assert (response.status_code, response.json()["error"]) == (422, "invalid")
