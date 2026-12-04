"""The conflicts of a bid, from every origin: list, resolve (choose an option or answer in your own words), reopen."""

from __future__ import annotations

from fastapi import APIRouter

from ..domain.records import Rec
from ..ledger import Ledger
from .deps import BidDep, LedgerDep, Svc
from .wire import ConflictView, ResolveIn

router = APIRouter()


def conflict_view(ledger: Ledger, c: Rec) -> ConflictView:
    """A conflict with who said each of its facts."""
    return ConflictView.model_validate({**c, "voices": ledger.voices(c)})


@router.get("/api/bids/{bid}/conflicts")
async def list_conflicts(bid: BidDep, ledger: LedgerDep) -> list[ConflictView]:
    return [conflict_view(ledger, c) for c in ledger.state().conflicts]


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/resolve")
async def resolve(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str, body: ResolveIn) -> ConflictView:
    c = ledger.resolve(conflict_id, body.option, body.text, source="ui")
    svc.summaries.notify_change(ledger)
    return conflict_view(ledger, c)


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/reopen")
async def reopen(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str) -> ConflictView:
    c = ledger.reopen(conflict_id, source="ui")
    svc.summaries.notify_change(ledger)
    return conflict_view(ledger, c)
