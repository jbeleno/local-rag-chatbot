"""Single questions, without a conversation."""

from typing import Any

from fastapi import APIRouter

from app.answering.service import Answer
from app.api.dependencies import ServicesDep, choose_writer
from app.api.presenters import citation_info, document_ids, sources_event, usage_info
from app.api.schemas import (
    ErrorResponse,
    QueryDocsResponse,
    QueryHybridResponse,
    QueryRequest,
    QueryResponse,
)

router = APIRouter(
    prefix="/api/chat", tags=["Single questions"], responses={503: {"model": ErrorResponse}}
)


@router.post("/query")
async def query(services: ServicesDep, request: QueryRequest) -> QueryResponse:
    """Ask the documents."""
    answer = await services.answerer.ask(request.query, await choose_writer(services, request))
    return QueryResponse(**_common(request, answer), sources=document_ids(answer))


@router.post("/query-docs")
async def query_docs(services: ServicesDep, request: QueryRequest) -> QueryDocsResponse:
    """Ask the documents. If they do not contain the answer, it says so."""
    answer = await services.answerer.ask(request.query, await choose_writer(services, request))
    return QueryDocsResponse(**_common(request, answer), sources=document_ids(answer))


@router.post("/query-hybrid")
async def query_hybrid(services: ServicesDep, request: QueryRequest) -> QueryHybridResponse:
    """Ask the documents and the web. The question is sent to a search engine."""
    writer = await choose_writer(services, request)
    answer = await services.answerer.ask(request.query, writer, mode="hybrid")
    return QueryHybridResponse(
        **_common(request, answer),
        sources_docs=document_ids(answer),
        sources_web=[r.url for r in answer.sources.web_results],
        web_results=sources_event(answer.sources).web_results,
    )


def _common(request: QueryRequest, answer: Answer) -> dict[str, Any]:
    sources = sources_event(answer.sources)
    return {
        "answer": answer.text,
        "query": request.query,
        "relevant_chunks": sources.relevant_chunks,
        "citations": [citation_info(c) for c in answer.citations],
        "found": answer.found,
        "unsupported": answer.unsupported,
        "answered_by": sources.answered_by,
        "usage": usage_info(answer.usage),
    }
