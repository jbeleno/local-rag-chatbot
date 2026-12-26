"""Information about the server."""

from typing import Any

from fastapi import APIRouter

from app.api.dependencies import ServicesDep
from app.retrieval.models import E5_SMALL

router = APIRouter(tags=["System"])


@router.get("/health")
async def health(services: ServicesDep) -> dict[str, Any]:
    """The API is up; ``llm_status`` says whether Ollama and its model are too."""
    settings = services.settings
    return {
        "status": "healthy",
        "llm_model": settings.llm_model,
        "llm_status": await services.providers.default_status(),
        "embedding_model": E5_SMALL.repo,
        "ollama_url": settings.ollama_base_url,
        "memory_enabled": settings.memory_enabled,
        "max_upload_mb": settings.max_upload_mb,
        "web_search": {
            "enabled": settings.web_search_enabled,
            "duckduckgo": {"status": "available" if services.models.web else "unavailable"},
        },
    }


@router.get("/api")
async def api_index(services: ServicesDep) -> dict[str, Any]:
    return {
        "message": "Local RAG Chatbot API",
        "version": services.settings.api_version,
        "docs": "/docs",
        "endpoints": {
            "documents": {
                "upload": "/api/documents/upload",
                "list": "/api/documents/list",
                "text": "/api/documents/{document_id}/text",
                "file": "/api/documents/{document_id}/file",
                "delete": "/api/documents/{document_id}",
            },
            "chat": {
                "message": "/api/chat/message",
                "stream": "/api/chat/message/stream",
                "history": "/api/chat/history/{session_id}",
                "clear_history": "/api/chat/history/{session_id}",
            },
            "providers": {
                "list": "/api/providers",
                "models": "/api/providers/{provider_id}/models",
                "test": "/api/providers/{provider_id}/test",
            },
            "rag": {
                "query": "/api/chat/query",
                "query_docs": "/api/chat/query-docs",
                "query_hybrid": "/api/chat/query-hybrid",
            },
        },
    }
