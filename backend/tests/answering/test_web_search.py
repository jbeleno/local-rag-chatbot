"""The web is optional: if it fails, the documents still answer."""

import asyncio

import pytest

from app.answering import web_search
from app.answering.web_search import DuckDuckGoSearch, WebResult


@pytest.fixture
def ddgs(monkeypatch):
    class Fake:
        rows: list = []  # noqa: RUF012

        def __init__(self, timeout):
            pass

        def text(self, query, max_results):
            if isinstance(Fake.rows, Exception):
                raise Fake.rows
            return Fake.rows[:max_results]

    monkeypatch.setattr(web_search, "DDGS", Fake)
    return Fake


def search():
    return asyncio.run(DuckDuckGoSearch(max_results=2).search("café"))


def test_only_web_links_are_accepted(ddgs):
    ddgs.rows = [
        {"title": "Malo", "body": "x", "href": "javascript:alert(1)"},
        {"title": "Bueno", "body": "Dato", "href": "https://example.org/a"},
    ]
    assert search() == [WebResult("Bueno", "Dato", "https://example.org/a")]


def test_a_failed_search_is_an_empty_one(ddgs):
    ddgs.rows = RuntimeError("rate limited")
    assert search() == []
