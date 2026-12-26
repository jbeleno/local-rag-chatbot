"""The language model, served by Ollama."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx
import ollama

from app.core.config import Settings

Role = Literal["system", "user", "assistant"]
ModelStatus = Literal["ready", "unreachable", "model_missing"]


@dataclass(frozen=True, slots=True)
class Turn:
    role: Role
    content: str


class ModelError(RuntimeError):
    """The model cannot answer. The code is what the interface translates."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class LanguageModel(Protocol):
    def stream(self, turns: Sequence[Turn]) -> AsyncIterator[str]: ...
    async def status(self) -> ModelStatus: ...


class OllamaModel:
    def __init__(self, settings: Settings):
        self._client = ollama.AsyncClient(host=settings.ollama_base_url)
        # The interface asks often: a slow Ollama counts as unreachable
        self._probe = ollama.AsyncClient(host=settings.ollama_base_url, timeout=2)
        self._url = settings.ollama_base_url
        self._model = settings.llm_model
        self._keep_alive = settings.llm_keep_alive
        self._options = {
            "temperature": settings.llm_temperature,
            "top_p": settings.llm_top_p,
            "num_ctx": settings.llm_num_ctx,
            "num_predict": settings.llm_max_tokens,
        }

    async def stream(self, turns: Sequence[Turn]) -> AsyncIterator[str]:
        try:
            parts = await self._client.chat(
                model=self._model,
                messages=[{"role": turn.role, "content": turn.content} for turn in turns],
                stream=True,
                keep_alive=self._keep_alive,
                options=self._options,
            )
            async for part in parts:
                if part.message.content:
                    yield part.message.content
        except ollama.ResponseError as error:
            raise self._explain(error) from error
        except (ConnectionError, httpx.TransportError) as error:
            raise ModelError(
                "model_unreachable", f"Failed to connect to Ollama at {self._url}"
            ) from error

    async def status(self) -> ModelStatus:
        try:
            await self._probe.show(self._model)
        except ollama.ResponseError as error:
            return "model_missing" if error.status_code == 404 else "unreachable"
        except (ConnectionError, httpx.HTTPError):
            return "unreachable"
        return "ready"

    def _explain(self, error: ollama.ResponseError) -> ModelError:
        if error.status_code == 404:
            return ModelError(
                "model_missing",
                f"Ollama does not have the model. Download it with: ollama pull {self._model}",
            )
        return ModelError("model_failed", "Ollama could not generate the answer")
