"""Domain errors to HTTP. Unexpected ones are logged and never described to the client."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.answering.llm import ModelError
from app.documents.errors import DocumentError

logger = logging.getLogger(__name__)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DocumentError)
    async def document_error(_request: Request, error: DocumentError) -> JSONResponse:
        status = 413 if error.code == "too_large" else 400
        return _response(status, error.code, str(error))

    @app.exception_handler(ModelError)
    async def model_error(_request: Request, error: ModelError) -> JSONResponse:
        return _response(503, error.code, str(error))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _response(500, "internal", "Internal server error")


def _response(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse({"error": code, "detail": detail}, status_code=status)
