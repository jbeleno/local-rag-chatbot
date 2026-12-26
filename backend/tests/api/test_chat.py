"""Conversation endpoints."""

from datetime import UTC, datetime, timedelta

import pytest

from app.answering.llm import ModelError
from tests.api.helpers import read_events

SESSION = "test_session_12345"


def ask(client, query, **extra):
    body = {"query": query, "session_id": SESSION, **extra}
    return client.post("/api/chat/message", json=body)


def stream(client, query):
    body = {"query": query, "session_id": SESSION}
    with client.stream("POST", "/api/chat/message/stream", json=body) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        return read_events(response)


def history(client):
    return client.get(f"/api/chat/history/{SESSION}").json()["messages"]


def test_a_conversation_is_saved_whole(client):
    for number in range(8):
        assert ask(client, f"Pregunta {number}").status_code == 200

    assert [m["role"] for m in history(client)] == ["user", "assistant"] * 8
    [session] = client.get("/api/chat/sessions?limit=5").json()["sessions"]
    assert session["message_count"] == 16
    assert session["title"] == "Pregunta 0"


def test_deleting_a_conversation_removes_everything(client):
    ask(client, "Hola")
    assert client.delete(f"/api/chat/history/{SESSION}").status_code == 200
    assert history(client) == []
    assert client.get("/api/chat/sessions").json()["total"] == 0
    assert client.delete("/api/chat/sessions/cleanup-empty").json()["deleted_count"] == 0


def test_timestamps_carry_their_offset(client):
    ask(client, "Hola")
    [session] = client.get("/api/chat/sessions").json()["sessions"]
    stamps = [session["created_at"], session["updated_at"]]
    stamps += [m["created_at"] for m in history(client)]
    for stamp in stamps:
        parsed = datetime.fromisoformat(stamp)
        assert parsed.utcoffset() == timedelta(0)
        assert abs(datetime.now(UTC) - parsed) < timedelta(minutes=1)


@pytest.mark.parametrize(
    "body",
    [
        {"query": "", "session_id": "s"},
        {"query": "   ", "session_id": "s"},
        {"query": "a" * 5001, "session_id": "s"},
        {"query": "Hola"},
        {"query": "Hola", "session_id": ""},
        {"query": "Hola", "session_id": "../x"},
    ],
)
def test_invalid_messages_are_rejected(client, body):
    assert client.post("/api/chat/message", json=body).status_code == 422


def test_an_unknown_mode_stays_in_the_documents(client, web):
    assert ask(client, "Hola", mode="internet").json()["mode"] == "docs"
    assert web.queries == []


def test_the_stream_sends_sources_words_and_the_checked_answer(client, add, model):
    document = add("piso.md", "La fianza son dos meses.")
    model.reply = "La fianza son dos meses."
    events = stream(client, "¿Cuánto es la fianza?")

    assert [name for name, _ in events] == ["sources", *["token"] * 5, "done"]
    assert events[0][1]["relevant_chunks"][0]["content"] == "La fianza son dos meses."
    assert "".join(data["text"] for name, data in events if name == "token") == model.reply
    done = events[-1][1]
    assert done["answer"] == "La fianza son dos meses [1]."
    assert done["citations"][0]["document_id"] == document.id

    saved = history(client)[-1]
    assert (saved["content"], saved["status"]) == (done["answer"], "complete")
    assert saved["citations"] == done["citations"]


def test_a_deleted_document_leaves_its_citation_empty(client, add, model):
    document = add("piso.md", "La fianza son dos meses.")
    model.reply = "La fianza son dos meses."
    ask(client, "¿Cuánto es la fianza?")
    client.delete(f"/api/documents/{document.id}")
    [citation] = history(client)[-1]["citations"]
    assert citation == {
        "number": 1,
        "chunk_id": None,
        "document_id": None,
        "filename": None,
        "version": None,
        "section": "",
        "page": None,
        "quote": "",
    }


def test_a_citation_keeps_pointing_at_the_version_it_read(client, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply = "La fianza son dos meses."
    ask(client, "¿Cuánto es la fianza?")
    document = add("piso.md", "La fianza son tres meses.")
    [citation] = history(client)[-1]["citations"]
    assert (citation["version"], citation["quote"]) == (1, "La fianza son dos meses.")
    old = client.get(f"/api/documents/{document.id}/text?version=1").json()
    assert old["chunks"][0]["id"] == citation["chunk_id"]


def test_without_ollama_the_reason_reaches_the_client(client, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.error = ModelError("model_unreachable", "Failed to connect to Ollama")

    response = ask(client, "¿Cuánto es la fianza?")
    assert response.status_code == 503
    assert response.json()["error"] == "model_unreachable"

    events = stream(client, "¿Cuánto es la fianza?")
    assert events[-1] == (
        "error",
        {"error": "model_unreachable", "detail": "Failed to connect to Ollama"},
    )
    assert history(client) == []


def test_if_the_model_dies_halfway_what_it_wrote_is_kept(client, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply, model.fail_after = "La fianza son dos meses.", 3
    model.error = ModelError("model_failed", "crash")
    assert stream(client, "¿Cuánto es la fianza?")[-1][0] == "error"
    question, answer = history(client)
    assert question["content"] == "¿Cuánto es la fianza?"
    assert (answer["content"], answer["status"]) == ("La fianza son [1]", "stopped")


def test_unexpected_errors_are_not_described(settings, models, services, monkeypatch, client):
    def fail(*args):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(services.conversations, "messages", fail)
    client._transport.raise_server_exceptions = False
    response = client.get(f"/api/chat/history/{SESSION}")
    assert response.status_code == 500
    assert "secret" not in response.text


def test_null_characters_do_not_reach_the_database(client):
    assert ask(client, "¿Cuánto\0 es?").status_code == 200
    assert history(client)[0]["content"] == "¿Cuánto es?"
