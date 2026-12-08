"""The changes feed: everything the team and the chat changed on top of the built bid, and what each document changed,
already worded; and undo of the edits."""

from __future__ import annotations

from fastapi import APIRouter

from ..domain.records import Rec
from ..ledger import BadRequest, Ledger
from ..summaries import arrange_ops
from .deps import BidDep, LedgerDep, Svc
from .wire import ChangeView, Ok

router = APIRouter()

DOC_PREFIX = "doc:"
_SHOWN = ("values", "replaced", "removed", "kept", "stale", "added", "settled", "raised", "corrections")


def document_rows(ledger: Ledger) -> list[Rec]:
    """One row for each document that has something to show (a team correction it was weighed against counts), worded like
    a ledger row but never undone as a whole."""
    return [{"id": f"{DOC_PREFIX}{e['doc_no']}", "op": "document", "source": "document", "at": e["at"], "fact_id": None,
             "undone": False, "fields": e} for e in ledger.document_changes() if any(e[k] for k in _SHOWN)]


def _when(row: Rec) -> str:
    return str(row.get("at") or "")[:19]  # the log writes `...Z`, a result `...+00:00`: the seconds place both


@router.get("/api/bids/{bid}/changes")
async def list_changes(bid: BidDep, ledger: LedgerDep) -> list[ChangeView]:
    rows = sorted([*ledger.corrections(), *document_rows(ledger)], key=_when, reverse=True)  # stable: ties keep the log's order
    return [ChangeView.model_validate(c) for c in rows]


@router.post("/api/bids/{bid}/changes/{change_id}/undo")
async def undo(bid: BidDep, ledger: LedgerDep, svc: Svc, *, change_id: str) -> Ok:
    if change_id.startswith(DOC_PREFIX):
        raise BadRequest("what a document changed cannot be undone as a whole; reject a link on the fact instead")
    ledger.undo(change_id, source="ui", on_overview=lambda record: arrange_ops.undo(bid, record))  # a stale move: Conflict, 409
    svc.summaries.notify_change(ledger)
    return Ok()
