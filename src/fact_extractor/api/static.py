"""The built frontend. Registered last, so every API route wins. `index.html` is served with no-cache (a new build must show
at once); the hashed bundles under `assets/` never change and are cached for a year."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, Response

from ..ledger import BadRequest, NotFound
from .deps import Svc

router = APIRouter()
BUILD_COMMAND = "npm --prefix web install && npm --prefix web run build"
NOT_BUILT = (
    "<!doctype html><title>fact-extractor web</title><h1>The frontend is not built</h1>"
    f"<p>Run <code>{BUILD_COMMAND}</code> from the repository root, then reload.</p>"
    "<p>The API is running at <code>/api/status</code>.</p>")
NO_CACHE = {"Cache-Control": "no-cache"}
IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


@router.get("/{path:path}", include_in_schema=False)
async def frontend(path: str, svc: Svc) -> Response:
    if path == "api" or path.startswith("api/"):
        raise NotFound("not found")
    if "\x00" in path:
        raise BadRequest("a path cannot hold a NUL character")
    index = svc.static / "index.html"
    if not index.is_file():
        return HTMLResponse(NOT_BUILT)
    target = (svc.static / path).resolve()
    if not target.is_relative_to(svc.static.resolve()):
        raise NotFound("not found")  # a path that leaves the folder
    if path and target.is_file():
        return FileResponse(target, headers=IMMUTABLE if path.startswith("assets/") else NO_CACHE)
    return FileResponse(index, headers=NO_CACHE)
