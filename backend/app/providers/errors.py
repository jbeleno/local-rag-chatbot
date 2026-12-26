"""What went wrong with a provider, without repeating what it wrote: it could echo the key."""

from collections.abc import Mapping
from typing import Any

from app.answering.llm import ModelError

MESSAGES = {
    "key_missing": "This provider needs a key",
    "key_rejected": "The provider did not accept the key",
    "no_credit": "The account has no credit left or reached its spending limit",
    "rate_limited": "Too many requests: the provider asks to wait",
    "model_unknown": "The provider does not have that model",
    "not_allowed": "The key has no permission for that",
    "too_long": "The question and its passages do not fit in the model",
    "refused": "The provider declined to answer",
    "provider_busy": "The provider is overloaded or takes too long",
    "provider_failed": "The provider failed",
    "provider_rejected": "The provider did not understand the request",
    "provider_unreachable": "There is no connection with the provider",
    "redirected": "The address sends to another place, and the key does not follow it",
    "not_compatible": "What answers at that address does not speak the expected API",
    "interrupted": "The connection was cut before the end of the answer",
    "consent_needed": "Accept first that the question and the passages are sent there",
    "address_missing": "This provider needs an address",
}

# Not the word "billing": Groq links to that page when the limit is only of requests per minute
_NO_CREDIT = (
    "insufficient_quota",
    "insufficient balance",
    "insufficient credits",
    "credit_balance",
    "credit balance",
    "spend_limit",
    "usage_limit",
)
_BAD_KEY = ("invalid_api_key", "api key not valid", "invalid api key", "incorrect api key")
_NO_MODEL = (
    "model_not_found",
    "invalid_model",
    "invalid model",
    "model not exist",
    "not a valid model",
    "no endpoints found",
)
_TOO_LONG = (
    "context_length",
    "context length",
    "maximum context",
    "context size",
    "too long",
)
_BY_TEXT = (
    ("key_rejected", _BAD_KEY),
    ("no_credit", _NO_CREDIT),
    ("model_unknown", _NO_MODEL),
    ("too_long", _TOO_LONG),
    ("provider_busy", ("overloaded",)),
)
_BY_STATUS = {
    401: "key_rejected",
    402: "no_credit",
    403: "not_allowed",
    408: "provider_busy",
    413: "too_long",
    429: "rate_limited",
    503: "provider_busy",
    504: "provider_busy",
    529: "provider_busy",
}


class SettingsError(ValueError):
    """The user wrote something that cannot be saved. The code is what the interface translates."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def model_error(code: str) -> ModelError:
    return ModelError(code, MESSAGES[code])


def explain(status: int, body: Any = None) -> ModelError:
    """The reason behind an HTTP status and the error that came with it."""
    if 300 <= status < 400:
        return model_error("redirected")
    if status not in (401, 402):
        text = _words(body)
        for code, marks in _BY_TEXT:
            if any(mark in text for mark in marks):
                return model_error(code)
        if status == 404:
            return model_error("model_unknown" if "model" in text else "not_compatible")
    default = "provider_failed" if status >= 500 else "provider_rejected"
    return model_error(_BY_STATUS.get(status, default))


def _words(body: Any) -> str:
    if not isinstance(body, Mapping):
        return str(body or "").lower()
    error = body.get("error", body)
    if not isinstance(error, Mapping):
        return str(error).lower()
    return " ".join(str(error.get(name, "")) for name in ("code", "type", "message")).lower()
