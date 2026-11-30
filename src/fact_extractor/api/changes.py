"""The changes feed: everything the team and the chat changed on top of the built bid, already worded, and undo."""

from __future__ import annotations

from fastapi import APIRouter

from .deps import BidDep, LedgerDep, Svc
from .wire import ChangeView, Ok

router = APIRouter()


@router.get("/api/bids/{bid}/changes")
async def list_changes(bid: BidDep, ledger: LedgerDep) -> list[ChangeView]:
    return [ChangeView.model_validate(c) for c in ledger.corrections()]


@router.post("/api/bids/{bid}/changes/{change_id}/undo")
async def undo(bid: BidDep, ledger: LedgerDep, svc: Svc, *, change_id: str) -> Ok:
    ledger.undo(change_id, source="ui")
    svc.summaries.notify_change(ledger)
    return Ok()
