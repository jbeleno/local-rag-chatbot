"""The questions, and a throwaway library with the documents that answer them."""

import json
import re
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db.database import Database
from app.db.migrate import upgrade_database
from app.documents.indexer import Indexer
from app.documents.library import Library
from app.documents.storage import FileStore
from app.retrieval.models import OnnxEmbedder
from app.retrieval.store import PassageStore
from evals import CORPUS


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    # "ajuste" picks the constants; "prueba" checks them on questions they have not seen
    split: str
    kind: str
    question: str
    history: list[str] = field(default_factory=list)
    document: str | None = None
    page: int | None = None
    # Literal fragment of the document that contains the answer
    evidence: str = ""
    # Each group lists the accepted forms of one datum that the answer must contain
    facts: list[list[str]] = field(default_factory=list)

    @property
    def is_answerable(self) -> bool:
        return self.document is not None


def load_questions() -> list[Question]:
    return [
        Question(**row) for row in json.loads((CORPUS.parent / "questions.json").read_text("utf-8"))
    ]


@dataclass(frozen=True, slots=True)
class EvalLibrary:
    store: PassageStore
    embedder: OnnxEmbedder
    signature: str


@contextmanager
def eval_library(
    chunk_size: int, noise: Path | None = None, extra: Iterable[tuple[str, bytes]] = ()
) -> Iterator[EvalLibrary]:
    """Index ``corpus/``, plus the paragraphs of a SQuAD-format file as distractors."""
    with TemporaryDirectory(prefix="rag-evals-") as folder:
        url = f"sqlite:///{folder}/evals.db"
        upgrade_database(url)
        database = Database(url)
        files, embedder = FileStore(Path(folder) / "documents"), OnnxEmbedder()
        library = Library(database, files)
        indexer = Indexer(database, files, embedder, chunk_size)
        for name, data in [*_corpus(), *_noise(noise), *extra]:
            indexer.index(library.add(name, data).version_id)
        yield EvalLibrary(PassageStore(database), embedder, indexer.signature)
        database.dispose()


def _corpus() -> Iterator[tuple[str, bytes]]:
    for path in sorted(CORPUS.iterdir()):
        yield path.name, path.read_bytes()


def _noise(path: Path | None) -> Iterator[tuple[str, bytes]]:
    if path is None:
        return
    for number, article in enumerate(json.loads(path.read_text("utf-8"))["data"]):
        text = "\n\n".join(paragraph["context"] for paragraph in article["paragraphs"])
        yield f"noise-{number}.txt", text.encode()


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[*`]", "", text).split()).lower()
