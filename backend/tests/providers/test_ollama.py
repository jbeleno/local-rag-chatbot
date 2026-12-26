"""Ollama's failures become reasons the interface can explain."""

import asyncio

import pytest

from app.answering.llm import ModelError, Turn, Usage
from app.core.config import Settings
from app.providers.catalog import CATALOG
from app.providers.connection import Connection
from app.providers.ollama_api import OllamaModel
from tests.providers.fake_server import Reply, collect, ollama_answer

OLLAMA = next(p for p in CATALOG if p.id == "ollama")


def build(url):
    settings = Settings(_env_file=None, llm_max_tokens=77)
    return OllamaModel(Connection(OLLAMA, url, "qwen2.5:7b"), settings)


def test_it_streams_with_the_configured_options(server):
    server.replies["/api/chat"] = ollama_answer("Hola", " mundo")
    assert collect(build(server.url)) == ["Hola", " mundo", Usage(12, 5)]
    asked = server.requests[0].json
    assert asked["options"]["num_predict"] == 77
    # What a model writes to itself would count against that limit
    assert asked["think"] is False
    assert asked["messages"] == [{"role": "user", "content": "Hola"}]


def test_an_answer_that_reaches_the_limit_is_marked(server):
    server.replies["/api/chat"] = ollama_answer("Hola", reason="length")
    assert collect(build(server.url))[-1].is_cut


def test_it_lists_the_installed_models(server):
    body = b'{"models": [{"model": "qwen2.5:7b"}, {"model": "gpt-oss:120b-cloud"}]}'
    server.replies["/api/tags"] = Reply(body)
    models = asyncio.run(build(server.url).models())
    assert [m.id for m in models] == ["qwen2.5:7b", "gpt-oss:120b-cloud"]


@pytest.mark.parametrize(
    ("reply", "code"),
    [
        (Reply(b'{"error": "model not found"}', status=404), "model_missing"),
        (Reply(b'{"error": "out of memory"}', status=500), "model_failed"),
        (ollama_answer("Hola", is_cut=True), "interrupted"),
        (Reply(b"", status=307, headers={"Location": "/otro"}), "model_failed"),
    ],
)
def test_errors_have_a_code(server, reply, code):
    server.replies["/api/chat"] = reply
    with pytest.raises(ModelError) as error:
        collect(build(server.url))
    assert error.value.code == code
    assert len(server.requests) == 1


def test_ollama_is_not_running():
    model = build("http://127.0.0.1:9")
    with pytest.raises(ModelError) as error:
        collect(model)
    assert error.value.code == "model_unreachable"
    with pytest.raises(ModelError):
        asyncio.run(model.models())


def test_a_question_for_this_computer_ignores_the_proxy_of_the_system(server, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, server.url)
    with pytest.raises(ModelError) as error:
        collect(build("http://127.0.0.1:9"))
    assert error.value.code == "model_unreachable"
    assert server.requests == []


def test_the_system_turn_is_kept(server):
    server.replies["/api/chat"] = ollama_answer("Hola")
    collect(build(server.url), [Turn("system", "Reglas"), Turn("user", "Hola")])
    assert [m["role"] for m in server.requests[0].json["messages"]] == ["system", "user"]
