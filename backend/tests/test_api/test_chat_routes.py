"""Chat endpoints with memory."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.core.dependencies import get_chat_service
from app.main import app


def test_message_is_remembered(client, sample_session_id):
    for query in ("Me llamo Ada", "¿Cómo me llamo?"):
        response = client.post(
            "/api/chat/message", json={"query": query, "session_id": sample_session_id}
        )
        assert response.status_code == 200

    history = client.get(f"/api/chat/history/{sample_session_id}").json()
    assert [m["role"] for m in history["messages"]] == ["user", "assistant"] * 2

    [session] = client.get("/api/chat/sessions?limit=5").json()["sessions"]
    assert session["message_count"] == 4

    assert client.delete(f"/api/chat/history/{sample_session_id}").status_code == 200
    assert client.get(f"/api/chat/history/{sample_session_id}").json()["total"] == 0
    assert client.delete("/api/chat/sessions/cleanup-empty").json()["deleted_count"] == 1


def test_timestamps_carry_their_offset(client, sample_session_id):
    client.post("/api/chat/message", json={"query": "Hola", "session_id": sample_session_id})

    [session] = client.get("/api/chat/sessions").json()["sessions"]
    messages = client.get(f"/api/chat/history/{sample_session_id}").json()["messages"]
    stamps = [session["created_at"], session["updated_at"], *(m["created_at"] for m in messages)]

    for stamp in stamps:
        parsed = datetime.fromisoformat(stamp)
        assert parsed.utcoffset() == timedelta(0)
        assert abs(datetime.now(timezone.utc) - parsed) < timedelta(minutes=1)


@pytest.mark.parametrize(
    "body",
    [
        {"query": "", "session_id": "s"},
        {"query": "   ", "session_id": "s"},
        {"query": "Hola"},
        {"query": "Hola", "session_id": ""},
    ],
)
def test_invalid_message_is_rejected(client, body):
    assert client.post("/api/chat/message", json=body).status_code == 422


@pytest.mark.parametrize(
    "method, path, attribute",
    [
        ("post", "/api/chat/message", "chat"),
        ("get", "/api/chat/history/s", "get_conversation_history"),
        ("delete", "/api/chat/history/s", "clear_conversation"),
        ("get", "/api/chat/sessions", "list_sessions"),
    ],
)
def test_service_errors_become_500(client, method, path, attribute):
    service = MagicMock()
    getattr(service, attribute).side_effect = RuntimeError("boom")
    app.dependency_overrides[get_chat_service] = lambda: service
    try:
        kwargs = {"json": {"query": "Hola", "session_id": "s"}} if method == "post" else {}
        assert getattr(client, method)(path, **kwargs).status_code == 500
    finally:
        app.dependency_overrides.clear()
