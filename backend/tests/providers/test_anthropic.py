"""Claude through its official library, against a server that speaks the Messages API."""

import asyncio
import json
from dataclasses import replace

import pytest

from app.answering.llm import ModelError, Turn, Usage
from app.providers.anthropic_api import AnthropicModel
from app.providers.catalog import CATALOG
from app.providers.connection import Connection
from tests.providers.fake_server import Reply, anthropic_answer, anthropic_event, collect

ANTHROPIC = next(p for p in CATALOG if p.id == "anthropic")
MESSAGES = "/v1/messages"
KEY = "sk-ant-secret-1234"


def build(url: str) -> AnthropicModel:
    return AnthropicModel(Connection(ANTHROPIC, url, "claude-opus-5-6", KEY), max_tokens=900)


def failure(model: AnthropicModel) -> str:
    with pytest.raises(ModelError) as error:
        collect(model)
    assert KEY not in str(error.value)
    return error.value.code


def test_it_streams_the_text_and_what_it_spent(server):
    server.replies[MESSAGES] = anthropic_answer("Dos", " meses")
    turns = [
        Turn("system", "Reglas"),
        Turn("user", "Hola"),
        Turn("assistant", "Buenas"),
        Turn("user", "¿Y la fianza?"),
    ]
    assert collect(build(server.url), turns) == ["Dos", " meses", Usage(12, 5)]
    asked = server.requests[0].json
    assert asked["system"] == "Reglas"
    assert [m["role"] for m in asked["messages"]] == ["user", "assistant", "user"]
    assert asked["max_tokens"] == 900
    assert "temperature" not in asked


def test_it_only_uses_the_key_it_was_given(server, monkeypatch):
    """Not what the user has in the terminal for other programs."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ambient-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "ambient-token")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "X-Gateway: ambient\nauthorization: ambient")
    server.replies[MESSAGES] = anthropic_answer("Hola")
    collect(build(server.url))
    sent = json.dumps(server.requests[0].headers)
    assert KEY in sent
    assert "ambient" not in sent


@pytest.mark.parametrize(
    ("status", "kind", "message", "code"),
    [
        (401, "authentication_error", f"invalid x-api-key {KEY}", "key_rejected"),
        (402, "billing_error", "x", "no_credit"),
        (400, "invalid_request_error", "Your credit balance is too low", "no_credit"),
        (400, "invalid_request_error", "prompt is too long: 300000 tokens", "too_long"),
        (403, "permission_error", "x", "not_allowed"),
        (404, "not_found_error", "model: claude-x", "model_unknown"),
        (429, "rate_limit_error", "x", "rate_limited"),
        (500, "api_error", "x", "provider_failed"),
        (529, "overloaded_error", "Overloaded", "provider_busy"),
    ],
)
def test_errors_have_a_code(server, status, kind, message, code):
    error = {"type": "error", "error": {"type": kind, "message": message}}
    server.replies[MESSAGES] = Reply(json.dumps(error).encode(), status=status)
    assert failure(build(server.url)) == code
    assert len(server.requests) == 1


def test_a_cut_in_the_middle_is_not_a_finished_answer(server):
    server.replies[MESSAGES] = anthropic_answer("Dos", " me", is_cut=True)
    assert failure(build(server.url)) == "interrupted"


def test_an_end_without_a_reason_is_a_cut_too(server):
    server.replies[MESSAGES] = replace(anthropic_answer("Dos", is_cut=True), is_cut=False)
    assert failure(build(server.url)) == "interrupted"


@pytest.mark.parametrize(
    ("kind", "code"), [("overloaded_error", "provider_busy"), ("api_error", "provider_failed")]
)
def test_a_failure_after_the_first_words(server, kind, code):
    answer = anthropic_answer("Dos", is_cut=True)
    error = anthropic_event({"type": "error", "error": {"type": kind, "message": "x"}})
    server.replies[MESSAGES] = replace(answer, body=[*answer.body, error])
    assert failure(build(server.url)) == code


@pytest.mark.parametrize(
    ("reason", "expected"), [("refusal", "refused"), ("max_tokens", Usage(12, 5, is_cut=True))]
)
def test_the_reason_to_stop(server, reason, expected):
    server.replies[MESSAGES] = anthropic_answer("Dos", reason=reason)
    if isinstance(expected, str):
        assert failure(build(server.url)) == expected
    else:
        assert collect(build(server.url))[-1] == expected


def test_the_key_does_not_follow_a_redirection(server):
    server.replies[MESSAGES] = Reply(b"", status=307, headers={"Location": f"{server.url}/other"})
    assert failure(build(server.url)) == "redirected"
    assert [r.path for r in server.requests] == [MESSAGES]


def test_without_connection():
    assert failure(build("http://127.0.0.1:9")) == "provider_unreachable"


def test_stopping_the_answer_closes_the_connection(server):
    server.replies[MESSAGES] = replace(anthropic_answer("Dos", is_cut=True), hangs=True)

    async def stop_after_the_first_word():
        stream = build(server.url).stream([Turn("user", "Hola")])
        await anext(stream)
        await stream.aclose()

    asyncio.run(stop_after_the_first_word())
    assert server.client_left.wait(2)


def test_it_lists_the_models_with_their_names(server):
    model = {
        "type": "model",
        "id": "claude-opus-5-6",
        "display_name": "Claude Opus 5.6",
        "created_at": "2026-01-01T00:00:00Z",
    }
    page = {"data": [model], "has_more": False, "first_id": None, "last_id": None}
    server.replies["/v1/models"] = Reply(json.dumps(page).encode())
    models = asyncio.run(build(server.url).models())
    assert [(m.id, m.name) for m in models] == [("claude-opus-5-6", "Claude Opus 5.6")]
