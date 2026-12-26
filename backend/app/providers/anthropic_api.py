"""Claude, with the Messages API of Anthropic and its official library."""

from collections.abc import AsyncGenerator, Iterator, Sequence
from contextlib import contextmanager

import httpx2
from anthropic import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
    DefaultAsyncHttpxClient,
)
from anthropic.types import MessageParam

from app.answering.llm import ModelInfo, Turn, Usage
from app.providers.connection import Connection
from app.providers.errors import explain, model_error

# A model that reasons is silent until it starts to write
_TIMEOUT = httpx2.Timeout(180, connect=10)
_IN_STREAM = {"overloaded_error": 529, "rate_limit_error": 429, "billing_error": 402}


class AnthropicModel:
    def __init__(self, connection: Connection, max_tokens: int):
        self._connection = connection
        self._max_tokens = max_tokens

    def _client(self) -> AsyncAnthropic:
        is_remote = self._connection.sends_to is not None
        client = AsyncAnthropic(
            api_key=self._connection.key or "",
            base_url=self._connection.base_url,
            max_retries=0,
            timeout=_TIMEOUT,
            http_client=DefaultAsyncHttpxClient(follow_redirects=False, trust_env=is_remote),
        )
        # The library adds the ones of ANTHROPIC_CUSTOM_HEADERS, which are for other programs
        client._custom_headers = {}
        return client

    async def stream(self, turns: Sequence[Turn]) -> AsyncGenerator[str | Usage]:
        system = "\n\n".join(turn.content for turn in turns if turn.role == "system")
        messages = [_message(turn) for turn in turns if turn.role != "system"]
        with _explained():
            async with (
                self._client() as client,
                client.messages.stream(
                    model=self._connection.model,
                    max_tokens=self._max_tokens,
                    system=system,
                    messages=messages,
                ) as answer,
            ):
                async for text in answer.text_stream:
                    yield text
                final = await answer.get_final_message()
        if final.stop_reason is None:
            raise model_error("interrupted")
        if final.stop_reason == "refusal":
            raise model_error("refused")
        yield Usage(
            final.usage.input_tokens,
            final.usage.output_tokens,
            is_cut=final.stop_reason in ("max_tokens", "model_context_window_exceeded"),
        )

    async def models(self) -> list[ModelInfo]:
        with _explained():
            async with self._client() as client:
                return [ModelInfo(m.id, m.display_name) async for m in client.models.list()]


def _message(turn: Turn) -> MessageParam:
    if turn.role == "assistant":
        return {"role": "assistant", "content": turn.content}
    return {"role": "user", "content": turn.content}


@contextmanager
def _explained() -> Iterator[None]:
    try:
        yield
    except APITimeoutError as error:
        raise model_error("provider_busy") from error
    except APIConnectionError as error:
        # It is the same error when there was no connection and when it was cut
        never_connected = isinstance(error.__cause__, httpx2.ConnectError)
        raise model_error("provider_unreachable" if never_connected else "interrupted") from error
    except APIStatusError as error:
        raise explain(_status_of(error), error.body) from error
    except APIError as error:
        raise model_error("not_compatible") from error
    except httpx2.HTTPError as error:
        raise model_error("interrupted") from error


def _status_of(error: APIStatusError) -> int:
    """An error in the middle of the answer arrives after a status of success."""
    if error.status_code >= 300:
        return error.status_code
    body = error.body
    detail = body.get("error") if isinstance(body, dict) else None
    kind = detail.get("type") if isinstance(detail, dict) else None
    return _IN_STREAM.get(str(kind), 500)
