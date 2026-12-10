"""Only this machine's own pages and tools may use the server. A request whose Host is not this machine (a page of another
site whose name was pointed here: DNS rebinding) or that a page of another site sent (its Origin is not the server's own)
is refused with 403 before any route runs. A request with no Origin (a same-origin GET, curl, a test client) goes on: a
browser always sends Origin with a request from another site that could change something."""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})
NOT_LOCAL = "this server answers only requests made to this machine (127.0.0.1 or localhost)"
OTHER_SITE = "a page from another site may not use this server"


def host_name(netloc: str) -> str:
    """`localhost:8765` -> `localhost`; `[::1]:8765` -> `[::1]`; lower case."""
    low = netloc.strip().lower()
    if low.startswith("["):
        return low.split("]", 1)[0] + "]"
    return low.rsplit(":", 1)[0]


def refusal(host: str, origin: str | None) -> str:
    """Why a request is refused, or "" when it may go on. `origin` is None when the request has no Origin header."""
    if host_name(host) not in LOCAL_NAMES:
        return NOT_LOCAL
    if origin is not None and urlsplit(origin).netloc.lower() != host.strip().lower():
        return OTHER_SITE  # another site's page; "null" (a sandboxed frame, a local file) has no netloc
    return ""


class LocalOnly:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            why = refusal(headers.get("host", ""), headers.get("origin"))
            if why:
                await JSONResponse({"detail": why}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
