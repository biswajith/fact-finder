"""What the ledger refuses, each with the HTTP status the web layer answers with."""

from __future__ import annotations


class LedgerError(Exception):
    status = 400


class BadRequest(LedgerError):
    status = 400


class NotFound(LedgerError):
    status = 404


class Conflict(LedgerError):
    status = 409
