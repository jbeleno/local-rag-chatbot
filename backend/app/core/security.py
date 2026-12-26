"""Keeps other websites away from a server that has no login.

The API holds private documents and trusts whoever reaches it, so a page open in the same
browser must not reach it: neither directly (Origin) nor through a domain that resolves to
this machine (Host, the DNS rebinding attack).
"""

from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
_OTHER_SITES = ("cross-site", "same-site")
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}
# The interactive docs load scripts from a CDN, and the browser's PDF viewer needs its own
_WITHOUT_POLICY = ("/docs", "/redoc", "/api/")
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


class SameSiteOnly:
    def __init__(self, app: ASGIApp, allowed_hosts: list[str]):
        self._app = app
        self._allowed_hosts = {host.lower() for host in allowed_hosts}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if (reason := self._rejection(scope["method"], scope["path"], headers)) is not None:
            response = JSONResponse({"error": "forbidden", "detail": reason}, status_code=403)
            await response(scope, receive, send)
            return
        is_page = not scope["path"].startswith(_WITHOUT_POLICY)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    response_headers.setdefault(name, value)
                if is_page:
                    response_headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
            await send(message)

        await self._app(scope, receive, send_with_headers)

    def _rejection(self, method: str, path: str, headers: Headers) -> str | None:
        host = headers.get("host", "")
        if "*" not in self._allowed_hosts and _hostname(host) not in self._allowed_hosts:
            return "Unknown host. Add it to ALLOWED_HOSTS to open the app under this name"
        origin = headers.get("origin")
        is_foreign = bool(origin) and urlsplit(origin or "").netloc != host
        if method not in _SAFE_METHODS and is_foreign:
            return "Requests from other websites are not accepted"
        # An image or a link of another website sends no Origin, but the browser says it here
        if path.startswith("/api/") and headers.get("sec-fetch-site") in _OTHER_SITES:
            return "Requests from other websites are not accepted"
        return None


def _hostname(host: str) -> str:
    return (host.rsplit(":", 1)[0] if host.rpartition(":")[2].isdigit() else host).lower()
