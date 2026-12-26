"""Retrieval pipeline: reranking, expansion, cache, hybrid mode."""
from app.core.config import settings
from tests.conftest import FakeDDGS, FakeEmbedder, FakeOllama, chunk


def test_reranking_reorders_candidates(rag):
    rag.add_documents(
        [chunk("gatos " * 3, index=0), chunk("los gatos duermen mucho de día", index=1)]
    )
    result = rag.query_docs_only("cuánto duermen los gatos")
    assert result["relevant_chunks"][0]["metadata"]["chunk_index"] == 1
    scores = [c["rerank_score"] for c in result["relevant_chunks"]]
    assert scores == sorted(scores, reverse=True)


def test_query_is_expanded_with_synonyms_before_searching(rag):
    rag.add_documents([chunk("un ejemplo cualquiera")])
    FakeEmbedder.calls.clear()
    rag.query_docs_only("dame un ejemplo")
    assert "instancias" in FakeEmbedder.calls[0]


def test_repeated_question_hits_both_caches(rag):
    rag.add_documents([chunk("el sol es una estrella")])
    first = rag.query_docs_only("qué es el sol")
    FakeEmbedder.calls.clear()
    second = rag.query_docs_only("qué es el sol")
    assert second["answer"] == first["answer"]
    assert len(FakeOllama.prompts) == 1
    assert FakeEmbedder.calls == []


def test_new_context_is_not_served_from_cache(rag):
    rag.add_documents([chunk("el sol es una estrella")])
    rag.query_docs_only("qué es el sol")
    rag.add_documents([chunk("el sol está a 150 millones de km", document_id="doc2")])
    rag.query_docs_only("qué es el sol")
    assert len(FakeOllama.prompts) == 2


def test_cache_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_CACHE", False)
    from app.services.rag_service import RAGService

    rag = RAGService()
    rag.add_documents([chunk("el sol es una estrella")])
    rag.query_docs_only("qué es el sol")
    rag.query_docs_only("qué es el sol")
    assert len(FakeOllama.prompts) == 2


def test_prompt_follows_question_language(rag):
    rag.add_documents([chunk("Paris is the capital of France")])
    rag.query_docs_only("What is the capital of France?")
    assert "Respond in English" in FakeOllama.prompts[-1]


def test_hybrid_combines_documents_and_web(rag):
    rag.add_documents([chunk("precio del café en Colombia")])
    result = rag.query_hybrid("precio actual del café en Colombia")
    assert FakeDDGS.queries
    assert result["sources_docs"] == ["doc1"]
    assert "Dato de internet" in FakeOllama.prompts[-1]
    assert "precio del café en Colombia" in FakeOllama.prompts[-1]


def test_web_search_can_be_disabled(rag, monkeypatch):
    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", False)
    assert rag.query_hybrid("precio actual del café")["sources_web"] == []
    assert FakeDDGS.queries == []


def test_document_info_and_delete(rag):
    rag.add_documents([chunk("a", index=0), chunk("b", index=1)])
    assert rag.get_document_info("doc1")["chunks_count"] == 2
    assert rag.delete_document("doc1") == 2
    assert rag.get_document_ids() == []


def test_count_tokens(rag):
    assert rag.count_tokens("") == 0
    assert rag.count_tokens("Este es un texto en español con varias palabras.") > 5
