"""Ollama, with its own API: it can keep the model loaded and choose the size of the context."""

from collections.abc import AsyncGenerator, Sequence

import httpx
import ollama

from app.answering.llm import ModelError, ModelInfo, Turn, Usage
from app.core.config import Settings
from app.providers.connection import Connection
from app.providers.errors import model_error

# Loading a large model takes minutes, and the interface asks for the list often
_ANSWER_TIMEOUT = httpx.Timeout(300, connect=5)
_LIST_TIMEOUT = 2


class OllamaModel:
    def __init__(self, connection: Connection, settings: Settings):
        self._url = connection.base_url
        self._model = connection.model
        # A proxy of the system would take the question out of this computer
        self._direct = connection.sends_to is None
        self._keep_alive = settings.llm_keep_alive
        self._options = {
            "temperature": settings.llm_temperature,
            "top_p": settings.llm_top_p,
            "num_ctx": settings.llm_num_ctx,
            "num_predict": settings.llm_max_tokens,
        }

    def _client(self, timeout: httpx.Timeout | float) -> ollama.AsyncClient:
        return ollama.AsyncClient(
            host=self._url, timeout=timeout, follow_redirects=False, trust_env=not self._direct
        )

    async def stream(self, turns: Sequence[Turn]) -> AsyncGenerator[str | Usage]:
        is_complete = False
        try:
            async with self._client(_ANSWER_TIMEOUT) as client:
                parts = await client.chat(
                    model=self._model,
                    messages=[{"role": turn.role, "content": turn.content} for turn in turns],
                    stream=True,
                    # The passages already hold the answer: thinking only delays it
                    think=False,
                    keep_alive=self._keep_alive,
                    options=self._options,
                )
                async for part in parts:
                    if part.message.content:
                        yield part.message.content
                    if part.done:
                        is_complete = True
                        is_cut = part.done_reason == "length"
                        yield Usage(part.prompt_eval_count, part.eval_count, is_cut=is_cut)
        except ollama.ResponseError as error:
            raise self._explain(error) from error
        except (ConnectionError, httpx.ConnectError, httpx.ConnectTimeout) as error:
            message = f"Failed to connect to Ollama at {self._url}"
            raise ModelError("model_unreachable", message) from error
        except httpx.TransportError as error:
            raise model_error("interrupted") from error
        if not is_complete:
            raise model_error("interrupted")

    async def models(self) -> list[ModelInfo]:
        try:
            async with self._client(_LIST_TIMEOUT) as client:
                found = await client.list()
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError, ValueError) as error:
            message = f"Failed to connect to Ollama at {self._url}"
            raise ModelError("model_unreachable", message) from error
        names = [m.model for m in found.models if m.model]
        return [ModelInfo(name, name) for name in names]

    def _explain(self, error: ollama.ResponseError) -> ModelError:
        if error.status_code == 404:
            return ModelError(
                "model_missing",
                f"Ollama does not have the model. Download it with: ollama pull {self._model}",
            )
        return ModelError("model_failed", "Ollama could not generate the answer")
