"""The family of OpenAI: what each provider expects, and everything that can go wrong."""

import asyncio
import json
from dataclasses import replace

import pytest

from app.answering.llm import ModelError, Turn, Usage
from app.providers.catalog import CATALOG, Provider
from app.providers.connection import Connection
from app.providers.openai_api import OpenAIModel
from tests.providers.fake_server import Reply, collect, openai_answer

BY_ID = {provider.id: provider for provider in CATALOG}
CHAT = "/chat/completions"
KEY = "sk-secret-1234"


def build(url: str, provider: Provider = BY_ID["custom"], key: str | None = KEY) -> OpenAIModel:
    return OpenAIModel(Connection(provider, url, "a-model", key), max_tokens=900)


def failure(model: OpenAIModel) -> str:
    with pytest.raises(ModelError) as error:
        collect(model)
    assert KEY not in str(error.value)
    return error.value.code


def test_it_streams_the_text_and_what_it_spent(server):
    usage = {"prompt_tokens": 120, "completion_tokens": 7, "cost": 0.00042}
    server.replies[CHAT] = openai_answer("Dos", " meses", usage=usage)
    assert collect(build(server.url)) == ["Dos", " meses", Usage(120, 7, 0.00042)]
    asked = server.requests[0]
    assert asked.headers["authorization"] == f"Bearer {KEY}"
    assert asked.json["messages"] == [{"role": "user", "content": "Hola"}]
    assert asked.json["stream"] is True


def test_without_a_key_it_sends_none(server):
    server.replies[CHAT] = openai_answer("Hola")
    assert collect(build(server.url, key=None))[-1] == Usage()
    assert "authorization" not in server.requests[0].headers


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("openai", {"max_completion_tokens": 900, "stream_options": {"include_usage": True}}),
        ("groq", {"max_completion_tokens": 900, "stream_options": {"include_usage": True}}),
        (
            "deepseek",
            {
                "max_tokens": 900,
                "stream_options": {"include_usage": True},
                "thinking": {"type": "disabled"},
            },
        ),
        ("openrouter", {"max_tokens": 900}),
        ("mistral", {"max_tokens": 900}),
        ("llamacpp", {"stream_options": {"include_usage": True}}),
    ],
)
def test_each_provider_gets_only_the_fields_it_documents(server, provider, expected):
    server.replies[CHAT] = openai_answer("Hola")
    collect(build(server.url, BY_ID[provider]))
    asked = server.requests[0].json
    assert {k: v for k, v in asked.items() if k not in ("model", "messages", "stream")} == expected


def test_a_new_compatible_provider_is_only_an_entry(server):
    entry = Provider(id="new", name="New", base_url=server.url, body={"safe": True})
    server.replies[CHAT] = openai_answer("Hola")
    assert collect(build(server.url, entry))[0] == "Hola"
    assert server.requests[0].json["safe"] is True


@pytest.mark.parametrize(
    ("status", "error", "code"),
    [
        (401, {"message": f"Incorrect API key provided: {KEY}", "code": "invalid_api_key"}, None),
        (402, {"message": "Insufficient Balance"}, "no_credit"),
        (429, {"message": "You exceeded your quota", "code": "insufficient_quota"}, "no_credit"),
        (429, {"message": "x", "code": "project_spend_limit_exceeded"}, "no_credit"),
        (429, {"message": "Limit reached. Upgrade at /settings/billing"}, "rate_limited"),
        (404, {"message": "The model `x` does not exist", "code": "model_not_found"}, None),
        (400, {"message": "Model Not Exist"}, "model_unknown"),
        (400, {"message": "x is not a valid model ID"}, "model_unknown"),
        (400, {"code": "context_length_exceeded", "message": "x"}, "too_long"),
        (400, {"message": "bad field"}, "provider_rejected"),
        (403, {"message": "x"}, "not_allowed"),
        (404, {"message": "Not Found"}, "not_compatible"),
        (500, {"message": "x"}, "provider_failed"),
        (503, {"message": "Loading model"}, "provider_busy"),
    ],
)
def test_errors_have_a_code(server, status, error, code):
    server.replies[CHAT] = Reply(json.dumps({"error": error}).encode(), status=status)
    expected = code or {401: "key_rejected", 404: "model_unknown"}[status]
    assert failure(build(server.url)) == expected


def test_an_error_that_is_not_json(server):
    server.replies[CHAT] = Reply(b"<h1>Bad gateway</h1>", status=502, type="text/html")
    assert failure(build(server.url)) == "provider_failed"


def test_the_key_does_not_follow_a_redirection(server):
    server.replies[CHAT] = Reply(b"", status=307, headers={"Location": f"{server.url}/other"})
    assert failure(build(server.url)) == "redirected"
    assert [r.path for r in server.requests] == [CHAT]


def test_a_cut_in_the_middle_is_not_a_finished_answer(server):
    server.replies[CHAT] = openai_answer("Dos", " me", is_cut=True)
    assert failure(build(server.url)) == "interrupted"


def test_an_end_without_a_reason_is_a_cut_too(server):
    lines = [b'data: {"choices": [{"delta": {"content": "Dos"}}]}\n\n']
    server.replies[CHAT] = Reply(lines, type="text/event-stream")
    assert failure(build(server.url)) == "interrupted"


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ({"error": {"code": 502, "message": "x"}}, "provider_failed"),
        ({"error": {"code": 429, "message": "x"}}, "rate_limited"),
        ({"error": "overloaded"}, "provider_busy"),
        ({"choices": [{"delta": {}, "finish_reason": "content_filter"}]}, "refused"),
        ({"choices": [{"delta": {}, "finish_reason": "error"}]}, "provider_failed"),
        ("not json", "not_compatible"),
    ],
)
def test_a_failure_after_the_first_words(server, line, code):
    data = line if isinstance(line, str) else json.dumps(line)
    lines = [
        b'data: {"choices": [{"delta": {"content": "Dos"}}]}\n\n',
        f"data: {data}\n\n".encode(),
    ]
    server.replies[CHAT] = Reply(lines, type="text/event-stream")
    assert failure(build(server.url)) == code


def test_what_is_not_text_is_ignored(server):
    """Comments that keep the connection, reasoning apart, and content in typed parts."""
    parts = [{"type": "thinking", "thinking": []}, {"type": "text", "text": "Dos meses"}]
    chunks = [
        {"choices": [{"delta": {"reasoning_content": "mmm", "content": None}}]},
        {"choices": [{"delta": {"content": parts}, "finish_reason": "length"}]},
    ]
    lines = [b": OPENROUTER PROCESSING\n\n", b"event: x\n"]
    lines += [f"data: {json.dumps(c)}\n\n".encode() for c in chunks] + [b"data: [DONE]\n\n"]
    server.replies[CHAT] = Reply(lines, type="text/event-stream")
    assert collect(build(server.url)) == ["Dos meses", Usage(is_cut=True)]


@pytest.mark.parametrize(
    ("words", "text"),
    [
        (("<thi", "nk>a ver", "…</thi", "nk>\n\nDos", " meses"), "Dos meses"),
        (("<b>", "Dos meses"), "<b>Dos meses"),
        (("<",), "<"),
        (("<think>sin acabar",), ""),
        ((" ", "Dos <think>meses"), "Dos <think>meses"),
    ],
)
def test_the_reasoning_inside_the_answer_is_left_out(server, words, text):
    server.replies[CHAT] = openai_answer(*words)
    parts = collect(build(server.url))
    assert "".join(p for p in parts if isinstance(p, str)).strip() == text


def test_a_page_that_is_not_an_api(server):
    server.replies[CHAT] = Reply(b"<html></html>", type="text/html")
    assert failure(build(server.url)) == "not_compatible"


def test_without_connection():
    assert failure(build("http://127.0.0.1:9")) == "provider_unreachable"


def test_a_server_of_this_computer_ignores_the_proxy_of_the_system(server, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", server.url)
    assert failure(build("http://127.0.0.1:9")) == "provider_unreachable"
    assert server.requests == []


def test_stopping_the_answer_closes_the_connection(server):
    """Otherwise the provider would go on writing, and charging."""
    server.replies[CHAT] = replace(openai_answer("Dos", is_cut=True), hangs=True)

    async def stop_after_the_first_word():
        stream = build(server.url).stream([Turn("user", "Hola")])
        await anext(stream)
        await stream.aclose()

    asyncio.run(stop_after_the_first_word())
    assert server.client_left.wait(2)


@pytest.mark.parametrize(
    "body", [b'{"data": [{"id": "b"}, {"id": "a"}]}', b'[{"id": "b"}, {"id": "a"}]']
)
def test_it_lists_the_models(server, body):
    server.replies["/models"] = Reply(body)
    assert [m.id for m in asyncio.run(build(server.url).models())] == ["a", "b"]


def test_a_list_that_is_not_one(server):
    server.replies["/models"] = Reply(b'{"hello": 1}')
    with pytest.raises(ModelError) as error:
        asyncio.run(build(server.url).models())
    assert error.value.code == "not_compatible"
