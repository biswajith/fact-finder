"""How a refusal reaches the client: a JSON body `{"detail": ...}` (`wire.Refusal`, declared once as `4XX` in `create_app`) and the
status the error carries. A refusal written for the person (`Refused`, a ledger error, a model that is not available) keeps its
words; a damaged stored file is a 500 that names the file; any other ValueError is the server's own fault: a 500 with a fixed
sentence, the error in the log."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..domain.errors import Refused
from ..ledger import Clashing, LedgerError
from ..llm import ModelUnavailable
from ..store import DamagedFile, UnsafePath
from .views import clash_view
from .wire import ClashRefusal

log = logging.getLogger(__name__)
SERVER_FAULT = "something went wrong on the server; the details are in its log"


async def _ledger_error(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=e.status if isinstance(e, LedgerError) else 500)


async def _clashing(_: Request, e: Exception) -> JSONResponse:
    """Picks that cannot be given together: 409 with the pairs and their reasons, as `ClashRefusal` declares."""
    found = e.clashes if isinstance(e, Clashing) else []
    return JSONResponse(ClashRefusal(detail=str(e), clashes=[clash_view(x) for x in found]).model_dump(), status_code=409)


async def _unsafe_path(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": "not found"}, status_code=404)


async def _refused(_: Request, e: Exception) -> JSONResponse:
    """What was sent cannot be accepted (`Refused`), or no model is available: 400 with the message."""
    return JSONResponse({"detail": str(e)}, status_code=400)


async def _damaged(request: Request, e: Exception) -> JSONResponse:
    name = e.path.name if isinstance(e, DamagedFile) else "a file"
    log.error("%s %s: %s", request.method, request.url.path, e, exc_info=e)
    return JSONResponse({"detail": f"a stored file could not be read ({name}); the details are in the server log"}, status_code=500)


async def _server_fault(request: Request, e: Exception) -> JSONResponse:
    log.error("%s %s failed", request.method, request.url.path, exc_info=e)
    return JSONResponse({"detail": SERVER_FAULT}, status_code=500)


async def _invalid(_: Request, e: Exception) -> JSONResponse:
    errors = e.errors() if isinstance(e, RequestValidationError) else []
    first = errors[0] if errors else {}
    where = ".".join(str(p) for p in list(first.get("loc", ()))[1:])
    return JSONResponse({"detail": f"invalid request: {where} {first.get('msg', '')}".strip()}, status_code=400)


def install(app: FastAPI) -> None:
    app.add_exception_handler(LedgerError, _ledger_error)
    app.add_exception_handler(Clashing, _clashing)
    app.add_exception_handler(Refused, _refused)
    app.add_exception_handler(ModelUnavailable, _refused)
    app.add_exception_handler(UnsafePath, _unsafe_path)
    app.add_exception_handler(DamagedFile, _damaged)
    app.add_exception_handler(ValueError, _server_fault)
    app.add_exception_handler(RequestValidationError, _invalid)
