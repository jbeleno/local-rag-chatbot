"""Domain errors to HTTP. Unexpected ones are logged and never described to the client."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.answering.llm import ModelError
from app.documents.errors import DocumentError

logger = logging.getLogger(__name__)

_HTTP_CODES = {404: "not_found", 413: "too_large"}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DocumentError)
    async def document_error(_request: Request, error: DocumentError) -> JSONResponse:
        status = 413 if error.code == "too_large" else 400
        return _response(status, error.code, str(error))

    @app.exception_handler(ModelError)
    async def model_error(_request: Request, error: ModelError) -> JSONResponse:
        return _response(503, error.code, str(error))

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        return _response(
            error.status_code, _HTTP_CODES.get(error.status_code, "invalid"), error.detail
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        return _response(422, "invalid", jsonable_encoder(error.errors()))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _response(500, "internal", "Internal server error")


def _response(status: int, code: str, detail: Any) -> JSONResponse:
    return JSONResponse({"error": code, "detail": detail}, status_code=status)
