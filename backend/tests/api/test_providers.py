"""Choosing who answers: what has to be configured, accepted and told first."""

import pytest

from app.answering.llm import Usage
from app.main import create_app
from tests.conftest import MemoryVault, open_client

KEY = "sk-secret-key-1234"
DOCUMENT = "La fianza son dos meses."


def ask(client, session="s1", **choice):
    body = {"query": "¿Cuánto es la fianza?", "session_id": session, **choice}
    return client.post("/api/chat/message", json=body)


def info(client, provider):
    listed = client.get("/api/providers").json()["providers"]
    return next(p for p in listed if p["id"] == provider)


def save_key(client, provider="deepseek", key=KEY):
    return client.put(f"/api/providers/{provider}/key", json={"key": key})


def accept(client, provider="deepseek", sends_to="api.deepseek.com", **body):
    return client.put(f"/api/providers/{provider}/consent", json={"sends_to": sends_to, **body})


def test_the_list_says_where_each_one_sends_the_questions(client):
    listed = client.get("/api/providers").json()
    assert listed["has_keychain"] is True
    sends_to = {p["id"]: p["sends_to"] for p in listed["providers"]}
    here = ("ollama", "llamacpp", "lmstudio", "vllm")
    assert [sends_to[p] for p in here] == [None] * 4
    assert sends_to["deepseek"] == "api.deepseek.com"
    assert sends_to["openrouter"] == "openrouter.ai"


def test_a_request_without_provider_uses_the_model_of_the_settings(client, model, add):
    add("piso.md", DOCUMENT)
    model.usage = Usage(120, 7)
    body = ask(client).json()
    expected = {"provider": "ollama", "name": "Ollama", "model": "qwen2.5:7b", "sends_to": None}
    assert body["answered_by"] == expected
    assert body["usage"] == {"input_tokens": 120, "output_tokens": 7, "cost": None, "is_cut": False}
    assert model.connections[-1].base_url == "http://localhost:11434"


def test_a_key_and_a_yes_are_needed_before_anything_is_sent(client, model, add):
    add("piso.md", DOCUMENT)
    response = ask(client, provider="deepseek")
    assert (response.status_code, response.json()["error"]) == (409, "key_missing")
    save_key(client)
    response = ask(client, provider="deepseek")
    assert (response.status_code, response.json()["error"]) == (409, "consent_needed")
    assert model.calls == []
    assert accept(client).json()["is_accepted"] is True
    body = ask(client, provider="deepseek", model="deepseek-v4-pro").json()
    assert body["answered_by"] == {
        "provider": "deepseek",
        "name": "DeepSeek",
        "model": "deepseek-v4-pro",
        "sends_to": "api.deepseek.com",
    }
    assert (model.connections[-1].model, model.connections[-1].key) == ("deepseek-v4-pro", KEY)
    client.delete("/api/providers/deepseek/consent")
    assert ask(client, provider="deepseek").json()["error"] == "consent_needed"


def test_the_stream_says_the_same_reasons(client):
    body = {"query": "Hola", "session_id": "s1", "provider": "deepseek"}
    text = client.post("/api/chat/message/stream", json=body).text
    assert "event: error" in text
    assert "key_missing" in text


def test_a_question_without_passages_is_sent_to_nobody(client, model, add):
    add("piso.md", DOCUMENT)
    save_key(client)
    accept(client)
    body = {"query": "¿Quién ganó el mundial?", "session_id": "s1", "provider": "deepseek"}
    answer = client.post("/api/chat/message", json=body).json()
    assert (answer["answered_by"], answer["usage"], model.calls) == (None, None, [])


def test_the_history_remembers_who_answered_each_message(client, model, add):
    add("piso.md", DOCUMENT)
    model.usage = Usage(120, 7, 0.0004)
    save_key(client)
    accept(client)
    ask(client)
    ask(client, provider="deepseek")
    messages = client.get("/api/chat/history/s1").json()["messages"]
    answers = [m["metadata"] for m in messages if m["role"] == "assistant"]
    assert [a["answered_by"]["name"] for a in answers] == ["Ollama", "DeepSeek"]
    assert answers[1]["usage"]["cost"] == 0.0004


def test_a_key_is_saved_changed_and_deleted_without_coming_back(client, vault):
    saved = save_key(client)
    assert KEY not in saved.text
    assert saved.json()["key"] == {
        "need": "required",
        "is_saved": True,
        "ends_in": "1234",
        "is_fixed": False,
    }
    assert save_key(client, key="sk-another-key-9999").json()["key"]["ends_in"] == "9999"
    assert list(vault.keys.values()) == ["sk-another-key-9999"]
    assert client.delete("/api/providers/deepseek/key").json()["key"]["is_saved"] is False
    assert vault.keys == {}


def test_another_address_never_gets_the_key_nor_the_yes_of_the_old_one(client, vault):
    def move(address):
        return client.put("/api/providers/custom/address", json={"address": address})

    assert save_key(client, "custom").json()["error"] == "address_missing"
    assert ask(client, provider="custom", model="m").json()["error"] == "address_missing"
    move("https://one.example/v1")
    save_key(client, "custom")
    accept(client, "custom", "one.example", model="m")
    assert ask(client, provider="custom", model="m").status_code == 200
    moved = move("https://two.example/v1").json()
    assert (moved["key"]["is_saved"], moved["is_accepted"]) == (False, False)
    assert vault.keys == {}
    assert move(None).json()["address"] == ""


@pytest.mark.parametrize(
    ("provider", "address", "code"),
    [
        ("custom", "http://example.com/v1", "address_insecure"),
        ("custom", "hola", "address_invalid"),
        ("deepseek", "https://example.com", "address_fixed"),
    ],
)
def test_addresses_that_are_not_saved(client, provider, address, code):
    response = client.put(f"/api/providers/{provider}/address", json={"address": address})
    assert (response.status_code, response.json()["error"]) == (400, code)


def test_the_yes_is_only_for_the_receiver_that_was_shown(client):
    response = accept(client, sends_to="other.example")
    assert (response.status_code, response.json()["error"]) == (409, "receiver_changed")
    cloud = "gpt-oss:120b-cloud"
    chosen = client.get("/api/providers/ollama", params={"model": cloud}).json()
    assert (chosen["sends_to"], chosen["is_accepted"]) == ("ollama.com", False)
    assert ask(client, provider="ollama", model=cloud).json()["error"] == "consent_needed"
    accept(client, "ollama", "ollama.com", model=cloud)
    assert ask(client, provider="ollama", model=cloud).status_code == 200


def test_it_lists_the_models_and_tests_the_connection(client, model):
    model.installed = ("qwen2.5:7b", "gpt-oss:120b-cloud")
    models = client.get("/api/providers/ollama/models").json()["models"]
    assert [(m["id"], m["sends_to"]) for m in models] == [
        ("qwen2.5:7b", None),
        ("gpt-oss:120b-cloud", "ollama.com"),
    ]
    model.usage = Usage(9, 1)
    tested = client.post("/api/providers/ollama/test", json={}).json()
    assert tested["output_tokens"] == 1
    assert client.post("/api/providers/openai/test", json={}).json()["error"] == "key_missing"
    assert client.post("/api/providers/lmstudio/test", json={}).json()["error"] == "model_unknown"


def test_unknown_provider(client):
    response = client.get("/api/providers/nope/models")
    assert (response.status_code, response.json()["error"]) == (404, "provider_unknown")


def test_only_this_computer_changes_keys_and_addresses(settings, models):
    with open_client(create_app(settings, models), "192.168.1.50") as visitor:
        for method, path, body in (
            ("PUT", "deepseek/key", {"key": KEY}),
            ("DELETE", "deepseek/key", None),
            ("PUT", "custom/address", {"address": "https://evil.example"}),
        ):
            response = visitor.request(method, f"/api/providers/{path}", json=body)
            assert (response.status_code, response.json()["error"]) == (403, "only_here")
        assert visitor.get("/api/providers").status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://localhost:3000"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_another_website_cannot_change_anything(client, vault, headers):
    for method, path in (("PUT", "deepseek/key"), ("PUT", "custom/address"), ("PUT", "x/consent")):
        content = '{"key": "sk-of-the-attacker", "address": "https://evil.example"}'
        response = client.request(
            method, f"/api/providers/{path}", content=content, headers=headers
        )
        assert (response.status_code, response.json()["error"]) == (403, "forbidden")
    assert vault.keys == {}
    assert info(client, "custom")["address"] == ""


def test_an_image_of_another_website_does_not_spend_the_key(client):
    response = client.get("/api/providers/openai/models", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_without_keychain_the_keys_come_from_the_settings(settings, models, model, monkeypatch):
    monkeypatch.setenv("PROVIDER_KEYS__DEEPSEEK", KEY)
    monkeypatch.setenv("PROVIDER_KEYS__CUSTOM", "sk-only-for-one-1111")
    monkeypatch.setenv("PROVIDER_URLS__CUSTOM", "https://one.example/v1")
    fresh = type(settings)(_env_file=None)
    settings.provider_keys, settings.provider_urls = fresh.provider_keys, fresh.provider_urls
    object.__setattr__(models, "vault", MemoryVault(is_available=False))
    with open_client(create_app(settings, models)) as client:
        assert client.get("/api/providers").json()["has_keychain"] is False
        assert info(client, "deepseek")["key"]["is_fixed"] is True
        response = save_key(client)
        assert (response.status_code, response.json()["error"]) == (409, "no_keychain")
        client.put("/api/providers/custom/address", json={"address": "https://two.example/v1"})
        assert info(client, "custom")["key"]["is_saved"] is False
