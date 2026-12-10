"""The changes feed: everything the team and the chat changed on top of the built bid, and what each document changed,
already worded; and undo of the edits."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..chat.bidrecord import switch_due
from ..domain.records import Rec
from ..ledger import BadRequest
from ..summaries import arrange_ops
from .deps import BidDep, LedgerDep, Svc
from .feed import DOC_PREFIX, DUE_ID, document_rows, due_rows
from .wire import ChangeView, Ok

router = APIRouter()


def _when(row: Rec) -> str:
    return str(row.get("at") or "")[:19]  # the log writes `...Z`, a result `...+00:00`: the seconds place both


@router.get("/api/bids/{bid}/changes")
async def list_changes(bid: BidDep, ledger: LedgerDep) -> list[ChangeView]:
    rows = sorted([*ledger.corrections(), *document_rows(ledger), *due_rows(ledger)], key=_when, reverse=True)  # stable: ties keep the log's order
    return [ChangeView.model_validate(c) for c in rows]


@router.post("/api/bids/{bid}/changes/{change_id}/undo")
async def undo(bid: BidDep, ledger: LedgerDep, svc: Svc, *, change_id: str) -> Ok:
    if change_id == DUE_ID:
        await asyncio.to_thread(switch_due, ledger)
        svc.changed(ledger)
        return Ok()
    if change_id.startswith(DOC_PREFIX):
        raise BadRequest("what a document changed cannot be undone as a whole; reject a link on the fact instead")
    # a stale move: Conflict, 409. The thread does the file work; the notice below stays on the loop (the card runner needs it)
    await asyncio.to_thread(ledger.undo, change_id, source="ui", on_overview=lambda record: arrange_ops.undo(bid, record))
    svc.changed(ledger)
    return Ok()
