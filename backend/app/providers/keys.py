"""Where the keys live: the keychain of the system, never a file of the app or its database."""

import logging
import re
from typing import Protocol

import keyring.backend
import keyring.errors

from app.providers.errors import SettingsError

logger = logging.getLogger(__name__)

_SERVICE = "local-rag-chatbot"
# Others exist that write plain text to a file
_ENCRYPTED = ("macOS", "Windows", "SecretService", "libsecret", "kwallet")
_KEY = re.compile(r"[!-~]{1,1000}")
_HINT_LENGTH = 4
_SHOWS_HINT_FROM = 12


class KeyVault(Protocol):
    """Keys by account. An account is a provider at an address: a key never goes to another."""

    @property
    def is_available(self) -> bool: ...
    def read(self, account: str) -> str | None: ...
    def write(self, account: str, key: str) -> None: ...
    def delete(self, account: str) -> None: ...


class SystemKeychain:
    """macOS Keychain, Windows Credential Manager, or Secret Service and KWallet on Linux."""

    def __init__(self) -> None:
        backends = [b for b in keyring.backend.get_all_keyring() if _is_encrypted(b)]
        self._backend = max(backends, key=lambda b: b.priority, default=None)

    @property
    def is_available(self) -> bool:
        return self._backend is not None

    def read(self, account: str) -> str | None:
        if self._backend is None:
            return None
        try:
            return self._backend.get_password(_SERVICE, account)
        except keyring.errors.KeyringError as error:
            logger.warning("The keychain could not be read: %s", type(error).__name__)
            return None

    def write(self, account: str, key: str) -> None:
        if self._backend is None:
            raise SettingsError("no_keychain", "There is no keychain here. Use PROVIDER_KEYS")
        try:
            self._backend.set_password(_SERVICE, account, key)
        except keyring.errors.KeyringError as error:
            logger.warning("The keychain rejected the key: %s", type(error).__name__)
            raise SettingsError("no_keychain", "The keychain did not save the key") from None

    def delete(self, account: str) -> None:
        if self._backend is None or self.read(account) is None:
            return
        try:
            self._backend.delete_password(_SERVICE, account)
        except keyring.errors.KeyringError as error:
            logger.warning("The keychain did not delete the key: %s", type(error).__name__)
            raise SettingsError("no_keychain", "The keychain did not delete the key") from None


def clean_key(key: str) -> str:
    """A line break inside a key would end up in the message of a network error."""
    key = key.strip()
    if not _KEY.fullmatch(key):
        raise SettingsError("key_invalid", "That does not look like a key")
    return key


def key_hint(key: str) -> str:
    """The end of the key, to recognize it. Nothing if it is so short that it would give it away."""
    return key[-_HINT_LENGTH:] if len(key) >= _SHOWS_HINT_FROM else ""


def _is_encrypted(backend: keyring.backend.KeyringBackend) -> bool:
    return type(backend).__module__.removeprefix("keyring.backends.") in _ENCRYPTED
