"""Which providers there are, how each one is configured and who answers a question."""

from dataclasses import dataclass, replace
from typing import Literal

from fastapi.concurrency import run_in_threadpool

from app.answering.llm import ModelError, ModelInfo, Turn, Usage, Writer
from app.core.config import Settings
from app.db.models import ProviderSettings
from app.providers.address import clean_address
from app.providers.catalog import CATALOG, Provider
from app.providers.connect import Connect
from app.providers.connection import Connection
from app.providers.errors import SettingsError, model_error
from app.providers.keys import KeyVault, clean_key, key_hint
from app.providers.store import ProviderStore

ModelStatus = Literal["ready", "unreachable", "model_missing"]

_DEFAULT = "ollama"
# Nothing of the user: it only checks that the address, the key and the model work
_TEST = (Turn("user", "Reply only with: ok"),)


@dataclass(frozen=True, slots=True)
class ProviderState:
    connection: Connection
    # The end of the key, empty if it is too short to show it. None when there is no key
    key_hint: str | None
    # It comes from the settings of the server, so it cannot be changed from the interface
    has_fixed_key: bool
    # The user accepted that the questions go there, or they do not leave this computer
    is_accepted: bool


class Providers:
    def __init__(self, settings: Settings, store: ProviderStore, vault: KeyVault, connect: Connect):
        self._settings = settings
        self._store = store
        self._vault = vault
        self._connect = connect
        self._catalog = {provider.id: provider for provider in CATALOG}

    @property
    def has_keychain(self) -> bool:
        return self._vault.is_available

    def all(self) -> list[ProviderState]:
        saved = self._store.all()
        return [self._state(p, saved.get(p.id), None) for p in self._catalog.values()]

    def get(self, provider_id: str, model: str | None = None) -> ProviderState:
        if (provider := self._catalog.get(provider_id)) is None:
            raise SettingsError("provider_unknown", "There is no provider with that name")
        return self._state(provider, self._store.all().get(provider_id), model)

    def choose(self, provider_id: str | None = None, model: str | None = None) -> Writer:
        """Who answers. Raises ModelError if something has to be configured or accepted first.

        Without a provider, it is the one of the settings: whoever runs the server chose it.
        """
        state = self._ready(provider_id or _DEFAULT, model)
        if provider_id and not state.is_accepted:
            raise model_error("consent_needed")
        return Writer(state.connection.responder, self._connect(state.connection))

    async def models(self, provider_id: str) -> list[tuple[ModelInfo, str | None]]:
        """Each model, with who receives the questions if it is chosen."""
        connection = (await run_in_threadpool(self._reachable, provider_id, None)).connection
        found = await self._connect(connection).models()
        return [(info, replace(connection, model=info.id).sends_to) for info in found]

    async def test(self, provider_id: str, model: str | None) -> Usage:
        """Ask for one word. Raises ModelError with the reason if it does not work."""
        state = await run_in_threadpool(self._ready, provider_id, model)
        parts = [part async for part in self._connect(state.connection).stream(_TEST)]
        return next((part for part in parts if isinstance(part, Usage)), Usage())

    async def default_status(self) -> ModelStatus:
        connection = (await run_in_threadpool(self.get, _DEFAULT)).connection
        try:
            installed = {m.id for m in await self._connect(connection).models()}
        except ModelError:
            return "unreachable"
        name = connection.model
        return "ready" if {name, f"{name}:latest"} & installed else "model_missing"

    def save_key(self, provider_id: str, key: str) -> None:
        connection = self.get(provider_id).connection
        if connection.provider.key == "none":
            raise SettingsError("key_invalid", "This provider does not use a key")
        if not connection.base_url:
            raise SettingsError("address_missing", "Save the address before the key")
        self._vault.write(connection.account, clean_key(key))

    def delete_key(self, provider_id: str) -> None:
        self._vault.delete(self.get(provider_id).connection.account)

    def set_address(self, provider_id: str, address: str | None) -> None:
        """Change the address, or go back to the usual one. The key belonged to the old one."""
        before = self.get(provider_id).connection
        if not before.provider.has_own_address:
            raise SettingsError("address_fixed", "The address of this provider does not change")
        address = clean_address(address) if address else None
        if address != before.base_url:
            self._vault.delete(before.account)
        self._store.set_address(provider_id, address)

    def accept(self, provider_id: str, model: str | None, receiver: str) -> None:
        """The user lets the receiver they were shown get the questions."""
        if receiver != self.get(provider_id, model).connection.sends_to:
            raise SettingsError("receiver_changed", "The provider sends to another place now")
        self._store.accept(provider_id, receiver)

    def withdraw(self, provider_id: str) -> None:
        self._store.accept(self.get(provider_id).connection.provider.id, None)

    def _ready(self, provider_id: str, model: str | None) -> ProviderState:
        state = self._reachable(provider_id, model)
        if not state.connection.model:
            raise model_error("model_unknown")
        return state

    def _reachable(self, provider_id: str, model: str | None) -> ProviderState:
        state = self.get(provider_id, model)
        if not state.connection.base_url:
            raise model_error("address_missing")
        if state.connection.provider.key == "required" and not state.connection.key:
            raise model_error("key_missing")
        return state

    def _state(
        self, provider: Provider, saved: ProviderSettings | None, model: str | None
    ) -> ProviderState:
        usual = self._usual_address(provider)
        address = saved.base_url if saved and saved.base_url else usual
        place = Connection(provider, address, model or self._default_model(provider))
        own = self._vault.read(place.account) if provider.key != "none" and address else None
        # The key of the settings was written for the address of the settings
        fixed = self._settings.provider_keys.get(provider.id) if address == usual else None
        key = own or (fixed.get_secret_value() if fixed else None)
        connection = Connection(provider, address, place.model, key)
        accepted = saved.accepted_receiver if saved else None
        return ProviderState(
            connection,
            key_hint=key_hint(key) if key else None,
            has_fixed_key=bool(key and not own),
            is_accepted=connection.sends_to in (None, accepted),
        )

    def _usual_address(self, provider: Provider) -> str:
        if provider.id == _DEFAULT:
            return self._settings.ollama_base_url
        own = self._settings.provider_urls.get(provider.id)
        return clean_address(own) if own else provider.base_url

    def _default_model(self, provider: Provider) -> str:
        return self._settings.llm_model if provider.id == _DEFAULT else provider.default_model
