"""From a connection to what writes the answers. A new family is a line here."""

from collections.abc import Callable

from app.answering.llm import LanguageModel
from app.core.config import Settings
from app.providers.anthropic_api import AnthropicModel
from app.providers.connection import Connection
from app.providers.ollama_api import OllamaModel
from app.providers.openai_api import OpenAIModel

Connect = Callable[[Connection], LanguageModel]


def connector(settings: Settings) -> Connect:
    def connect(connection: Connection) -> LanguageModel:
        match connection.provider.family:
            case "ollama":
                return OllamaModel(connection, settings)
            case "openai":
                return OpenAIModel(connection, settings.provider_max_tokens)
            case "anthropic":
                return AnthropicModel(connection, settings.provider_max_tokens)

    return connect
