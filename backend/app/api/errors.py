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
from app.providers.errors import SettingsError

logger = logging.getLogger(__name__)

_HTTP_CODES = {404: "not_found", 413: "too_large"}
# Something has to be configured or accepted before asking again
_NOT_READY = ("consent_needed", "key_missing", "address_missing")
_SETTINGS_STATUS = {
    "only_here": 403,
    "provider_unknown": 404,
    "no_keychain": 409,
    "receiver_changed": 409,
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DocumentError)
    async def document_error(_request: Request, error: DocumentError) -> JSONResponse:
        status = 413 if error.code == "too_large" else 400
        return _response(status, error.code, str(error))

    @app.exception_handler(ModelError)
    async def model_error(_request: Request, error: ModelError) -> JSONResponse:
        return _response(409 if error.code in _NOT_READY else 503, error.code, str(error))

    @app.exception_handler(SettingsError)
    async def settings_error(_request: Request, error: SettingsError) -> JSONResponse:
        return _response(_SETTINGS_STATUS.get(error.code, 400), error.code, str(error))

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        return _response(
            error.status_code, _HTTP_CODES.get(error.status_code, "invalid"), error.detail
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        # Without the input: it can hold a key, and the client already knows what it sent
        reasons = [{name: e[name] for name in ("type", "loc", "msg")} for e in error.errors()]
        return _response(422, "invalid", jsonable_encoder(reasons))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _response(500, "internal", "Internal server error")


def _response(status: int, code: str, detail: Any) -> JSONResponse:
    return JSONResponse({"error": code, "detail": detail}, status_code=status)
