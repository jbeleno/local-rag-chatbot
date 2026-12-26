"""Any server that speaks the chat API of OpenAI: DeepSeek, OpenRouter, LM Studio, vLLM…"""

import json
from collections.abc import AsyncGenerator, AsyncIterator, Iterator, Mapping, Sequence
from contextlib import aclosing, contextmanager
from typing import Any

import httpx

from app.answering.llm import ModelInfo, Turn, Usage
from app.providers.connection import Connection
from app.providers.errors import explain, model_error
from app.providers.thinking import without_thinking

# A model that reasons is silent until it starts to write
_TIMEOUT = httpx.Timeout(180, connect=10)
_LIST_TIMEOUT = 15
_MAX_ERROR = 64 * 1024
_MAX_LIST = 20 * 1024 * 1024
# For the servers that end without a reason
_DONE = {"choices": [{"finish_reason": "stop"}]}
_FAILED = ("error", "insufficient_system_resource", "aborted")


class OpenAIModel:
    def __init__(self, connection: Connection, max_tokens: int):
        self._connection = connection
        self._max_tokens = max_tokens

    def _client(self, timeout: httpx.Timeout | float) -> httpx.AsyncClient:
        key, sends_to = self._connection.key, self._connection.sends_to
        return httpx.AsyncClient(
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=timeout,
            follow_redirects=False,
            # A proxy of the system would take the question out of this computer
            trust_env=sends_to is not None,
        )

    async def stream(self, turns: Sequence[Turn]) -> AsyncGenerator[str | Usage]:
        async with aclosing(self._stream(turns)) as parts:
            async for part in without_thinking(parts):
                yield part

    async def _stream(self, turns: Sequence[Turn]) -> AsyncGenerator[str | Usage]:
        url = f"{self._connection.base_url}/chat/completions"
        with _explained():
            async with (
                self._client(_TIMEOUT) as client,
                client.stream("POST", url, json=self._body(turns)) as response,
            ):
                await _check(response)
                if "text/event-stream" not in response.headers.get("content-type", ""):
                    raise model_error("not_compatible")
                async for part in _read_answer(response.aiter_lines()):
                    yield part

    async def models(self) -> list[ModelInfo]:
        with _explained():
            async with (
                self._client(_LIST_TIMEOUT) as client,
                client.stream("GET", f"{self._connection.base_url}/models") as response,
            ):
                await _check(response)
                found = _parse(await _read(response, _MAX_LIST))
        # Some answer with the bare list
        entries = found.get("data") if isinstance(found, Mapping) else found
        if not isinstance(entries, list):
            raise model_error("not_compatible")
        ids = [str(e["id"]) for e in entries if isinstance(e, Mapping) and e.get("id")]
        return [ModelInfo(id, id) for id in sorted(set(ids))]

    def _body(self, turns: Sequence[Turn]) -> dict[str, Any]:
        provider = self._connection.provider
        body = {
            "model": self._connection.model,
            "messages": [{"role": turn.role, "content": turn.content} for turn in turns],
            "stream": True,
            **provider.body,
        }
        if provider.limit_field:
            body[provider.limit_field] = self._max_tokens
        return body


async def _read_answer(lines: AsyncIterator[str]) -> AsyncIterator[str | Usage]:
    usage: Mapping[str, Any] = {}
    reason = None
    async for chunk in _chunks(lines):
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or ():
            reason = reason or choice.get("finish_reason")
            if text := _text((choice.get("delta") or {}).get("content")):
                yield text
    if reason is None:
        raise model_error("interrupted")
    if reason in _FAILED:
        raise model_error("provider_failed")
    if reason == "content_filter":
        raise model_error("refused")
    yield Usage(
        usage.get("prompt_tokens"),
        usage.get("completion_tokens"),
        usage.get("cost"),
        is_cut=reason in ("length", "model_length"),
    )


async def _chunks(lines: AsyncIterator[str]) -> AsyncIterator[Mapping[str, Any]]:
    async for line in lines:
        # The other lines are comments that keep the connection alive
        data = line.removeprefix("data:").strip() if line.startswith("data:") else ""
        if data == "[DONE]":
            yield _DONE
            return
        if not data:
            continue
        chunk = _parse(data)
        if not isinstance(chunk, Mapping):
            raise model_error("not_compatible")
        if error := chunk.get("error"):
            raise explain(_status_of(error), chunk)
        yield chunk


def _text(content: Any) -> str:
    """Mistral splits the content of its reasoning models in typed parts."""
    if isinstance(content, list):
        parts = [p for p in content if isinstance(p, Mapping) and p.get("type") == "text"]
        return "".join(str(p.get("text", "")) for p in parts)
    return content if isinstance(content, str) else ""


async def _check(response: httpx.Response) -> None:
    if not response.is_success:
        raise explain(response.status_code, _parse(await _read(response, _MAX_ERROR)))


async def _read(response: httpx.Response, limit: int) -> bytes:
    content = b""
    async for part in response.aiter_bytes():
        content += part
        if len(content) > limit:
            raise model_error("not_compatible")
    return content


def _parse(content: str | bytes) -> Any:
    try:
        return json.loads(content)
    except ValueError:
        return None


def _status_of(error: Any) -> int:
    code = error.get("code") if isinstance(error, Mapping) else None
    return code if isinstance(code, int) and 400 <= code < 600 else 500


@contextmanager
def _explained() -> Iterator[None]:
    try:
        yield
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError) as error:
        raise model_error("provider_unreachable") from error
    except httpx.TimeoutException as error:
        raise model_error("provider_busy") from error
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise model_error("interrupted") from error
