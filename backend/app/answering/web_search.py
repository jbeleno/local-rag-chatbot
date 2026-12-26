"""Web results through ``ddgs``, a metasearch engine that needs no key."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

from ddgs import DDGS

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 8


@dataclass(frozen=True, slots=True)
class WebResult:
    title: str
    snippet: str
    url: str


class WebSearch(Protocol):
    async def search(self, query: str) -> list[WebResult]: ...


class DuckDuckGoSearch:
    def __init__(self, max_results: int):
        self._max_results = max_results

    async def search(self, query: str) -> list[WebResult]:
        """A failed search is an empty one: the documents can still answer."""
        try:
            async with asyncio.timeout(_TIMEOUT_SECONDS):
                return await asyncio.to_thread(self._search, query)
        except Exception as error:
            logger.warning("Web search failed: %s", type(error).__name__)
            return []

    def _search(self, query: str) -> list[WebResult]:
        rows = DDGS(timeout=_TIMEOUT_SECONDS).text(query, max_results=self._max_results)
        return [
            WebResult(title=row.get("title", ""), snippet=row.get("body", ""), url=row["href"])
            for row in rows
            if urlsplit(row.get("href", "")).scheme in ("http", "https")
        ]
