"""Search over real documents with fake models."""

import numpy as np
import pytest

from app.retrieval.index import HybridIndex, Segment
from app.retrieval.retriever import Retriever, RetrieverOptions, standalone_question
from app.retrieval.store import PassageStore


@pytest.fixture
def retriever(services):
    return services.answerer._retriever


def test_the_passage_with_the_answer_comes_first(add, retriever):
    add("a.md", "# Normas\n\n## Perros\n\nPueden entrar atados.\n\n## Gatos\n\nEn transportín.")
    [first, *_] = retriever.search("¿pueden entrar los perros?").passages
    assert (first.section, first.text) == ("Normas › Perros", "Pueden entrar atados.")
    assert first.relevance > 0.5


def test_an_unrelated_question_is_not_relevant(add, retriever):
    add("a.txt", "El horario de la piscina.")
    result = retriever.search("capital de Australia")
    assert not result.is_relevant
    assert not result.library_is_empty


def test_passages_far_below_the_best_are_left_out(add, retriever):
    """They distract small models, which then say that the answer is not there."""
    add("a.md", "# Perros\n\nEntran atados.\n\n# Piscina\n\nAbre en junio.")
    assert [p.section for p in retriever.search("¿entran los perros?").passages] == ["Perros"]
    assert len(retriever.search("capital de Australia").passages) == 2


def test_an_empty_library_says_so(retriever):
    assert retriever.search("hola").library_is_empty


def test_new_deleted_and_updated_documents_are_seen_at_once(services, add, retriever):
    def found(question):
        return [p.text for p in retriever.search(question).passages if p.relevance > 0.5]

    document = add("a.txt", "La fianza son dos meses.")
    assert found("fianza") == ["La fianza son dos meses."]
    add("a.txt", "La fianza son tres meses.")
    assert found("fianza") == ["La fianza son tres meses."]
    services.library.delete(document.id)
    assert found("fianza") == []


def test_it_works_without_reranker(services, add, embedder):
    add("a.txt", "La fianza son dos meses.")
    store = PassageStore(services.database)
    retriever = Retriever(store, embedder, None, services.indexer.signature, RetrieverOptions())
    assert retriever.search("fianza").passages[0].text == "La fianza son dos meses."


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("¿Y en Berlín?", "¿Cuál es el tope por noche? ¿Y en Berlín?"),
        ("and for two cups?", "¿Cuál es el tope por noche? and for two cups?"),
        ("¿Cuánto?", "¿Cuál es el tope por noche? ¿Cuánto?"),
        ("E-42", "E-42"),
        ("¿Quién riega el huerto en agosto?", "¿Quién riega el huerto en agosto?"),
    ],
)
def test_a_follow_up_carries_the_previous_question(question, expected):
    assert standalone_question(question, "¿Cuál es el tope por noche?") == expected


def test_a_first_question_is_left_alone():
    assert standalone_question("¿Y en Berlín?", None) == "¿Y en Berlín?"


def test_words_find_what_the_vectors_miss():
    """Same vector for everything: only the exact code can decide."""
    texts = [f"código E-{i}" for i in range(50)]
    same = np.ones((50, 4), dtype=np.float32) / 2
    index = HybridIndex(lambda _: Segment.build(range(50), texts, same))
    index.sync(lambda: [(1, None)])
    assert 37 in [c.chunk_id for c in index.search(same[0], "¿qué es E-37?", 12)]


def test_documents_without_text_do_not_break_the_index():
    empty = Segment.build([], [], np.empty((0, 4), dtype=np.float32))
    index = HybridIndex(lambda _: empty)
    index.sync(lambda: [(1, None)])
    assert index.search(np.ones(4, dtype=np.float32), "algo", 5) == []


def test_a_document_without_chunks_does_not_break_the_others():
    full = Segment.build([7], ["la fianza"], np.ones((1, 4), dtype=np.float32) / 2)
    empty = Segment.build([], [], np.array([], dtype=np.float32))
    index = HybridIndex({1: empty, 2: full}.get)
    index.sync(lambda: [(1, None), (2, None)])
    found = index.search(np.ones(4, dtype=np.float32) / 2, "fianza", 5)
    assert [c.chunk_id for c in found] == [7]


@pytest.mark.parametrize("change", ["deleted", "replaced"])
def test_a_document_that_changes_while_the_index_loads(
    services, add, retriever, monkeypatch, change
):
    """The versions are listed first and read afterwards: in between, they may no longer be."""
    add("garaje.md", "El garaje cuesta diez euros.")
    document = add("piso.md", "La fianza son dos meses.")
    load, changes = retriever._index._load_segment, iter([True])

    def change_then_load(version_id):
        if next(changes, False):
            if change == "deleted":
                services.library.delete(document.id)
            else:
                add("piso.md", "La fianza son tres meses.")
        return load(version_id)

    monkeypatch.setattr(retriever._index, "_load_segment", change_then_load)
    texts = [p.text for p in retriever.search("¿fianza y garaje?").passages]
    expected = {"El garaje cuesta diez euros."}
    if change == "replaced":
        expected.add("La fianza son tres meses.")
    assert set(texts) == expected
