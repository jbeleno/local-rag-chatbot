"""Global fixtures. No Ollama, no model downloads, no network."""

import os
import zlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.answering.llm import ModelError, ModelInfo, Responder, Turn, Usage, Writer
from app.answering.web_search import WebResult
from app.core.config import Settings
from app.documents.library import DocumentSummary
from app.main import create_app
from app.providers.connection import Connection
from app.providers.errors import SettingsError
from app.retrieval.language import terms
from app.services import Models, Services

# Browser tests need the "e2e" dependency group
collect_ignore = [] if find_spec("playwright") else ["e2e"]


class FakeEmbedder:
    """Bag-of-words hashing: texts sharing words end up close."""

    signature = "fake"

    def __init__(self) -> None:
        self.embedded: list[str] = []

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        self.embedded += texts
        return np.array([self._vector(t) for t in texts], dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return self._vector(text)

    @staticmethod
    def _vector(text: str) -> np.ndarray:
        vector = np.zeros(256, dtype=np.float32)
        for term in terms(text):
            vector[zlib.crc32(term.encode()) % 256] += 1
        return vector / (np.linalg.norm(vector) or 1)


class FakeReranker:
    """Shared words, on the scale of the real scores: 50 or more is relevant."""

    def score(self, query: str, passages: list[str]) -> list[float]:
        wanted = set(terms(query))
        return [52.0 if wanted & set(terms(p)) else -40.0 for p in passages]


@dataclass
class FakeModel:
    """Answers with ``reply`` word by word, or with the last source if there is none."""

    reply: str | None = None
    error: ModelError | None = None
    fail_after: int | None = None
    usage: Usage | None = None
    installed: tuple[str, ...] = ("qwen2.5:7b",)
    calls: list[list[Turn]] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)

    def connect(self, connection: Connection) -> "FakeModel":
        self.connections.append(connection)
        return self

    async def stream(self, turns: Sequence[Turn]):
        self.calls.append(list(turns))
        if self.error and self.fail_after is None:
            raise self.error
        reply = self.reply if self.reply is not None else f"respuesta {len(self.calls)}"
        for i, word in enumerate(reply.split(" ")):
            if self.error and i == self.fail_after:
                raise self.error
            yield word if i == 0 else f" {word}"
        if self.usage:
            yield self.usage

    async def models(self) -> list[ModelInfo]:
        if self.error:
            raise self.error
        return [ModelInfo(name, name) for name in self.installed]

    @property
    def writer(self) -> Writer:
        return Writer(Responder("ollama", "Ollama", "fake"), self)

    @property
    def last_prompt(self) -> str:
        return self.calls[-1][-1].content


class MemoryVault:
    """A keychain that forgets. The tests never touch the real one."""

    def __init__(self, *, is_available: bool = True) -> None:
        self.is_available = is_available
        self.keys: dict[str, str] = {}

    def read(self, account: str) -> str | None:
        return self.keys.get(account)

    def write(self, account: str, key: str) -> None:
        if not self.is_available:
            raise SettingsError("no_keychain", "There is no keychain here")
        self.keys[account] = key

    def delete(self, account: str) -> None:
        self.keys.pop(account, None)


class FakeWeb:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str) -> list[WebResult]:
        self.queries.append(query)
        return [WebResult("Resultado", "Dato de internet", "https://example.org")]


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    """A new SQLite file, or the PostgreSQL of TEST_DATABASE_URL, emptied."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        return f"sqlite:///{tmp_path / 'memory.db'}"
    url = url.replace("postgresql://", "postgresql+psycopg://")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    return url


@pytest.fixture
def settings(tmp_path: Path, database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL=database_url,
        documents_dir=tmp_path / "documents",
        memory_db_path=tmp_path / "memory.db",
        chroma_persist_dir=tmp_path / "chroma_db",
        max_upload_mb=1,
    )


@pytest.fixture
def model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def vault() -> MemoryVault:
    return MemoryVault()


@pytest.fixture
def models(embedder: FakeEmbedder, model: FakeModel, vault: MemoryVault, web: FakeWeb) -> Models:
    return Models(embedder, FakeReranker(), model.connect, vault, web)


def open_client(app: FastAPI, address: str = "127.0.0.1") -> TestClient:
    return TestClient(app, base_url="http://localhost", client=(address, 50000))


@pytest.fixture
def client(settings: Settings, models: Models) -> Iterator[TestClient]:
    with open_client(create_app(settings, models)) as test_client:
        yield test_client


@pytest.fixture
def services(client: TestClient) -> Services:
    return client.app.state.services


@pytest.fixture
def add(services: Services) -> Callable[..., DocumentSummary]:
    """Store and index a document right away."""

    def add_document(filename: str, content: str | bytes) -> DocumentSummary:
        data = content.encode() if isinstance(content, str) else content
        added = services.library.add(filename, data)
        if added.needs_indexing:
            services.indexer.index(added.version_id)
        document = services.library.get(added.document_id)
        assert document is not None
        return document

    return add_document
