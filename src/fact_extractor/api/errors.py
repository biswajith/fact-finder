"""How a refusal reaches the client: a JSON body `{"detail": ...}` and the status the error carries."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..ledger import LedgerError
from ..llm import ModelUnavailable
from ..store import UnsafePath


async def _ledger_error(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=e.status if isinstance(e, LedgerError) else 400)


async def _unsafe_path(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": "not found"}, status_code=404)


async def _unavailable(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=400)


async def _bad_value(_: Request, e: Exception) -> JSONResponse:
    """A refusal whose message is for the user (a ValueError from the bid code)."""
    return JSONResponse({"detail": str(e)}, status_code=400)


async def _invalid(_: Request, e: Exception) -> JSONResponse:
    errors = e.errors() if isinstance(e, RequestValidationError) else []
    first = errors[0] if errors else {}
    where = ".".join(str(p) for p in list(first.get("loc", ()))[1:])
    return JSONResponse({"detail": f"invalid request: {where} {first.get('msg', '')}".strip()}, status_code=400)


def install(app: FastAPI) -> None:
    app.add_exception_handler(LedgerError, _ledger_error)
    app.add_exception_handler(ValueError, _bad_value)
    app.add_exception_handler(UnsafePath, _unsafe_path)
    app.add_exception_handler(ModelUnavailable, _unavailable)
    app.add_exception_handler(RequestValidationError, _invalid)
