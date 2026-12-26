"""One provider, at an address, with a model and its key: all that is needed to ask it."""

from dataclasses import dataclass, field

from app.answering.llm import Responder
from app.providers.address import receiver
from app.providers.catalog import Provider

# Ollama runs these models on its own servers
_CLOUD_MODEL = ("-cloud", ":cloud")
_OLLAMA_CLOUD = "ollama.com"


@dataclass(frozen=True, slots=True)
class Connection:
    provider: Provider
    base_url: str
    model: str = ""
    key: str | None = field(default=None, repr=False)

    @property
    def account(self) -> str:
        """The name of its key. It holds the address, so a key is never sent to another."""
        return f"{self.provider.id} {self.base_url}"

    @property
    def sends_to(self) -> str | None:
        """Who receives the question and the passages, or None if they stay on this computer."""
        if self.provider.family == "ollama" and self.model.endswith(_CLOUD_MODEL):
            return _OLLAMA_CLOUD
        return receiver(self.base_url)

    @property
    def responder(self) -> Responder:
        return Responder(self.provider.id, self.provider.name, self.model, self.sends_to)
