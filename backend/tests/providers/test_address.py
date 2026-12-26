"""Which addresses are accepted, and whether they leave this computer."""

import pytest

from app.providers.address import clean_address, receiver
from app.providers.catalog import CATALOG
from app.providers.connection import Connection
from app.providers.errors import SettingsError


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        (" https://API.example.com/v1/ ", "https://api.example.com/v1"),
        ("http://localhost:1234/v1/chat/completions", "http://localhost:1234/v1"),
        ("http://localhost:9931/v1/models", "http://localhost:9931/v1"),
        ("http://192.168.1.20:8000/v1", "http://192.168.1.20:8000/v1"),
        ("http://100.101.1.2:8000/v1", "http://100.101.1.2:8000/v1"),
        ("http://nas.local:8000", "http://nas.local:8000"),
        ("http://[::1]:8000/v1", "http://[::1]:8000/v1"),
    ],
)
def test_it_keeps_the_base_address(typed, saved):
    assert clean_address(typed) == saved


@pytest.mark.parametrize(
    ("typed", "code"),
    [
        ("", "address_invalid"),
        ("api.example.com/v1", "address_invalid"),
        ("ftp://example.com", "address_invalid"),
        ("file:///etc/passwd", "address_invalid"),
        ("javascript:alert(1)", "address_invalid"),
        ("https://user:secret@example.com/v1", "address_invalid"),
        ("https://example.com/v1?key=1", "address_invalid"),
        ("https://example.com:99999", "address_invalid"),
        ("http://[::1", "address_invalid"),
        ("http://169.254.169.254/latest", "address_invalid"),
        ("http://[::ffff:169.254.169.254]/latest", "address_invalid"),
        ("http://api.example.com/v1", "address_insecure"),
        ("http://8.8.8.8/v1", "address_insecure"),
    ],
)
def test_it_rejects_what_is_not_the_address_of_a_model(typed, code):
    with pytest.raises(SettingsError) as error:
        clean_address(typed)
    assert error.value.code == code


@pytest.mark.parametrize(
    ("address", "who"),
    [
        ("http://localhost:11434", None),
        ("http://127.0.0.1:1234/v1", None),
        ("http://[::1]:8000", None),
        ("http://host.docker.internal:11434", None),
        ("localhost:11434", None),
        ("http://192.168.1.20:8000/v1", "192.168.1.20:8000"),
        ("https://api.deepseek.com", "api.deepseek.com"),
        ("https://localhost.example.com", "localhost.example.com"),
        ("https://127.0.0.1.nip.io/v1", "127.0.0.1.nip.io"),
    ],
)
def test_who_receives_what_is_sent(address, who):
    assert receiver(address) == who


@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "glm-5.4:cloud"])
def test_the_cloud_models_of_ollama_leave_this_computer(model):
    ollama = next(p for p in CATALOG if p.id == "ollama")
    assert Connection(ollama, "http://localhost:11434", model).sends_to == "ollama.com"
    assert Connection(ollama, "http://localhost:11434", "qwen2.5:7b").sends_to is None


def test_the_addresses_of_the_catalogue_are_valid():
    for provider in CATALOG:
        if provider.base_url:
            assert clean_address(provider.base_url) == provider.base_url
