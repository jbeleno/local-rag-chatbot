"""The keychain: only one that encrypts, and nothing that gives a key away."""

import keyring.backend
import keyring.errors
import pytest

from app.providers.errors import SettingsError
from app.providers.keys import SystemKeychain, clean_key, key_hint


def backend(module: str, priority: float, error: Exception | None = None):
    """A keychain that says it comes from ``module``."""

    class Backend(keyring.backend.KeyringBackend):
        def __init__(self):
            self.saved = {}

        def get_password(self, service, username):
            if error:
                raise error
            return self.saved.get((service, username))

        def set_password(self, service, username, password):
            if error:
                raise error
            self.saved[service, username] = password

        def delete_password(self, service, username):
            del self.saved[service, username]

    Backend.priority = priority
    Backend.__module__ = module
    return Backend()


@pytest.fixture
def install(monkeypatch):
    return lambda *found: monkeypatch.setattr(keyring.backend, "get_all_keyring", lambda: found)


def test_it_saves_reads_and_deletes(install):
    install(backend("keyring.backends.fail", 0), backend("keyring.backends.macOS", 5))
    keychain = SystemKeychain()
    assert keychain.is_available
    keychain.write("deepseek https://api.deepseek.com", "sk-1")
    assert keychain.read("deepseek https://api.deepseek.com") == "sk-1"
    assert keychain.read("deepseek https://other.example") is None
    keychain.delete("deepseek https://api.deepseek.com")
    keychain.delete("deepseek https://api.deepseek.com")
    assert keychain.read("deepseek https://api.deepseek.com") is None


def test_a_file_in_plain_text_is_not_a_keychain(install):
    install(backend("keyrings.alt.file", 9), backend("keyring.backends.null", 1))
    keychain = SystemKeychain()
    assert not keychain.is_available
    assert keychain.read("x") is None
    with pytest.raises(SettingsError) as error:
        keychain.write("x", "sk-1")
    assert error.value.code == "no_keychain"


def test_a_locked_keychain_is_like_having_no_key(install, caplog):
    install(backend("keyring.backends.macOS", 5, keyring.errors.KeyringLocked("sk-secret")))
    keychain = SystemKeychain()
    assert keychain.read("x") is None
    with pytest.raises(SettingsError):
        keychain.write("x", "sk-secret")
    assert "sk-secret" not in caplog.text


@pytest.mark.parametrize(
    "key", ["", "   ", "sk-1\nX-Header: 1", "clave con espacios", "ñ", "k" * 2000]
)
def test_what_cannot_be_a_key(key):
    with pytest.raises(SettingsError) as error:
        clean_key(key)
    assert error.value.code == "key_invalid"


def test_the_hint_never_gives_away_a_short_key():
    assert clean_key("  sk-123456789\n") == "sk-123456789"
    assert key_hint("sk-1234567890") == "7890"
    assert key_hint("clave-corta") == ""
