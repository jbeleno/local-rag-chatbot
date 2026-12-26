"""Global pytest fixtures. No Ollama, no model downloads, no network."""
import os
import tempfile
import zlib
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="rag-tests-"))
os.environ["CHROMA_PERSIST_DIR"] = str(_TMP / "chroma")
os.environ["DOCUMENTS_DIR"] = str(_TMP / "documents")
os.environ["MEMORY_DB_PATH"] = str(_TMP / "memory.db")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["USE_POSTGRES"] = "false"

from types import SimpleNamespace  # noqa: E402

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import database, dependencies  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services import rag_service, reranking_service, web_search  # noqa: E402


class FakeEmbedder:
    """Bag-of-words hashing: texts sharing words end up close."""

    calls: list = []

    def __init__(self, *args, **kwargs):
        pass

    def encode(self, texts):
        FakeEmbedder.calls.append(texts)
        if isinstance(texts, str):
            return self._vector(texts)
        return np.array([self._vector(t) for t in texts])

    @staticmethod
    def _vector(text):
        vector = np.zeros(64)
        for word in text.lower().split():
            vector[zlib.crc32(word.strip("¿?.,").encode()) % 64] += 1
        return vector / (np.linalg.norm(vector) or 1)


class FakeCrossEncoder:
    def __init__(self, *args, **kwargs):
        pass

    def predict(self, pairs):
        return [len(set(q.lower().split()) & set(c.lower().split())) for q, c in pairs]


class FakeOllama:
    prompts: list = []

    def __init__(self, *args, **kwargs):
        pass

    def generate(self, model, prompt, options):
        FakeOllama.prompts.append(prompt)
        return SimpleNamespace(response=f"respuesta {len(FakeOllama.prompts)}")


class FakeDDGS:
    queries: list = []

    def text(self, query, max_results):
        FakeDDGS.queries.append(query)
        return [{"title": "Resultado", "body": "Dato de internet", "href": "https://example.org"}]


@pytest.fixture(autouse=True)
def fakes(monkeypatch, tmp_path):
    monkeypatch.setattr(rag_service, "SentenceTransformer", FakeEmbedder)
    monkeypatch.setattr(rag_service.ollama, "Client", FakeOllama)
    monkeypatch.setattr(reranking_service, "CrossEncoder", FakeCrossEncoder)
    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    for name in ("_rag_service", "_chat_service", "_document_processor"):
        monkeypatch.setattr(dependencies, name, None)
    FakeEmbedder.calls, FakeOllama.prompts, FakeDDGS.queries = [], [], []
    database.Base.metadata.drop_all(bind=database.engine)
    database.Base.metadata.create_all(bind=database.engine)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def rag():
    return dependencies.get_rag_service()


@pytest.fixture
def sample_session_id():
    return "test_session_12345"


def chunk(content, document_id="doc1", index=0):
    return {"content": content, "metadata": {"document_id": document_id, "chunk_index": index}}
