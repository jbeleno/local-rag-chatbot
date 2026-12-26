"""Conversations, with the answer whole or as it is written."""

from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.answering.llm import ModelError
from app.answering.service import Answer, Sources
from app.api.dependencies import ServicesDep, choose_writer
from app.api.presenters import (
    citation_info,
    document_ids,
    message_info,
    sources_event,
    usage_info,
)
from app.api.schemas import (
    ChatMessageRequest,
    ChatMessageResponse,
    CleanupResponse,
    ClearConversationResponse,
    ConversationHistoryResponse,
    ErrorResponse,
    SessionId,
    SessionInfo,
    SessionListResponse,
)

router = APIRouter(prefix="/api/chat", tags=["Chat"])


@router.post("/message", responses={503: {"model": ErrorResponse}})
async def send_message(services: ServicesDep, request: ChatMessageRequest) -> ChatMessageResponse:
    """Ask inside a conversation and wait for the whole answer."""
    writer = await choose_writer(services, request)
    answer = await services.chat.ask(request.query, request.session_id, request.mode, writer)
    return _message_response(request, answer)


@router.post("/message/stream", response_class=EventSourceResponse)
async def stream_message(
    services: ServicesDep, request: ChatMessageRequest
) -> AsyncIterator[ServerSentEvent]:
    """Ask and receive the answer as it is written. Close the connection to stop it.

    Events: `sources` (SourcesEvent), `token` (`{"text"}`), `done` (ChatMessageResponse)
    and `error` (ErrorResponse).
    """
    try:
        writer = await choose_writer(services, request)
        events = services.chat.stream(request.query, request.session_id, request.mode, writer)
        async with aclosing(events):
            async for event in events:
                if isinstance(event, Sources):
                    yield ServerSentEvent(event="sources", data=sources_event(event))
                elif isinstance(event, str):
                    yield ServerSentEvent(event="token", data={"text": event})
                else:
                    yield ServerSentEvent(event="done", data=_message_response(request, event))
    except ModelError as error:
        yield ServerSentEvent(
            event="error", data=ErrorResponse(error=error.code, detail=str(error))
        )


@router.get("/history/{session_id}")
def get_history(services: ServicesDep, session_id: SessionId) -> ConversationHistoryResponse:
    messages = [message_info(m) for m in services.conversations.messages(session_id)]
    return ConversationHistoryResponse(
        session_id=session_id, messages=messages, total=len(messages)
    )


@router.delete("/history/{session_id}")
def delete_history(services: ServicesDep, session_id: SessionId) -> ClearConversationResponse:
    """Delete the conversation and all its messages."""
    services.conversations.delete(session_id)
    return ClearConversationResponse(
        status="success",
        session_id=session_id,
        message="Conversation history cleared successfully.",
    )


@router.get("/sessions")
def list_sessions(
    services: ServicesDep, limit: Annotated[int, Query(ge=1, le=500)] = 50
) -> SessionListResponse:
    """Conversations, the most recent first."""
    sessions = [
        SessionInfo.model_validate(s, from_attributes=True)
        for s in services.conversations.sessions(limit)
    ]
    return SessionListResponse(sessions=sessions, total=len(sessions))


@router.delete("/sessions/cleanup-empty")
def delete_empty_sessions(services: ServicesDep) -> CleanupResponse:
    deleted = services.conversations.delete_empty()
    return CleanupResponse(
        status="success", deleted_count=deleted, message=f"Deleted {deleted} empty sessions"
    )


def _message_response(request: ChatMessageRequest, answer: Answer) -> ChatMessageResponse:
    sources = sources_event(answer.sources)
    return ChatMessageResponse(
        answer=answer.text,
        sources=document_ids(answer),
        relevant_chunks=sources.relevant_chunks,
        query=request.query,
        session_id=request.session_id,
        mode=request.mode,
        sources_web=[r.url for r in answer.sources.web_results],
        web_results=sources.web_results,
        citations=[citation_info(c) for c in answer.citations],
        found=answer.found,
        unsupported=answer.unsupported,
        answered_by=sources.answered_by,
        usage=usage_info(answer.usage),
    )
