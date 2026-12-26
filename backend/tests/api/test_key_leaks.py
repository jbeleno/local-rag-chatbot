"""Look for the key in everything that the app writes and returns, also when it fails."""

import json
import logging
from pathlib import Path

import pytest

from app.main import create_app
from app.providers.connect import connector
from app.services import Models
from tests.api.helpers import upload_and_wait
from tests.conftest import open_client
from tests.providers.fake_server import (
    FakeServer,
    Reply,
    anthropic_answer,
    anthropic_event,
    openai_answer,
)

KEY = "sk-very-secret-key-0987654321"
CHAT = {"deepseek": "/chat/completions", "anthropic": "/v1/messages"}


def echoes(provider: str) -> list[Reply]:
    """A provider that repeats the key in each of its errors, before and during the answer."""
    error = {"type": "error", "error": {"type": "x", "code": KEY, "message": f"Bad key {KEY}"}}
    body = json.dumps(error).encode()
    replies = [Reply(body, status=status) for status in (400, 401, 429, 500)]
    replies.append(Reply(b"", status=302, headers={"Location": f"https://evil.example/{KEY}"}))
    if provider == "anthropic":
        first = anthropic_answer("Dos", is_cut=True)
        in_stream = anthropic_event(error)
        replies += [anthropic_answer("Dos meses"), first]
    else:
        first = openai_answer("Dos", is_cut=True)
        in_stream = b"data: " + body + b"\n\n"
        replies += [openai_answer("Dos meses"), first]
    return [*replies, Reply([*first.body, in_stream], type="text/event-stream")]


@pytest.mark.parametrize("provider", ["deepseek", "anthropic"])
def test_the_key_only_goes_to_its_provider(provider, settings, models, vault, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    real = Models(models.embedder, models.reranker, connector(settings), vault, None)
    said: list[str] = []
    with FakeServer() as server:
        settings.provider_urls = {provider: server.url}
        with open_client(create_app(settings, real)) as client:

            def call(method: str, path: str, **options) -> None:
                response = client.request(method, path, **options)
                said.append(f"{response.headers} {response.text}")

            upload_and_wait(client, "piso.md", "La fianza son dos meses.")
            call("PUT", f"/api/providers/{provider}/key", json={"key": KEY})
            call("PUT", f"/api/providers/{provider}/key", json={"key": [KEY]})
            call("PUT", f"/api/providers/{provider}/key", json={"key": f"{KEY}\n{KEY}"})
            question = {"query": "¿Cuánto es la fianza?", "provider": provider}
            for number, reply in enumerate(echoes(provider)):
                server.replies[CHAT[provider]] = reply
                body = {**question, "session_id": f"s{number}"}
                call("POST", "/api/chat/message", json=body)
                call("POST", "/api/chat/message/stream", json=body)
                call("POST", "/api/chat/query", json=question)
                call("POST", f"/api/providers/{provider}/test", json={})
                call("GET", f"/api/chat/history/s{number}")
            for path in ("/api/providers", f"/api/providers/{provider}/models"):
                call("GET", path)
            for path in ("/health", "/api", "/api/chat/sessions", "/openapi.json"):
                call("GET", path)
        assert server.requests
        assert all(KEY in str(request.headers) for request in server.requests)
        assert not any(KEY.encode() in request.body for request in server.requests)

    assert "Dos meses" in "".join(said)
    assert KEY not in "".join(said)
    assert KEY not in caplog.text
    written = [path for path in Path(tmp_path).rglob("*") if path.is_file()]
    assert any(path.name == "memory.db" for path in written) or settings.database_url_setting
    assert [path for path in written if KEY.encode() in path.read_bytes()] == []


def test_the_key_of_the_settings_is_not_printed(settings, monkeypatch):
    monkeypatch.setenv("PROVIDER_KEYS__DEEPSEEK", KEY)
    fresh = type(settings)(_env_file=None)
    assert fresh.provider_keys["deepseek"].get_secret_value() == KEY
    assert KEY not in repr(fresh)
