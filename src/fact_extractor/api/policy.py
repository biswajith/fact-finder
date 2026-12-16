"""The company-rules check of a bid: whether the rules changed since it was checked, and checking again (`bid/policy.py`)."""

from __future__ import annotations

from fastapi import APIRouter

from ..bid.policy_check import check_again as check_policy_again
from ..bid.policy_check import rules_changed
from ..ledger import BadRequest
from .conflicts import latest_runs, conflict_view
from .deps import BidDep, LedgerDep, Svc
from .wire import ConflictView, PolicyStatusView

router = APIRouter()


@router.get("/api/bids/{bid}/policy")
async def policy_status(bid: BidDep) -> PolicyStatusView:
    """Whether the company rules on now differ from the ones the bid was last checked against (false when none is on and nothing was
    stored). The Conflicts page says so and offers to check again."""
    return PolicyStatusView(stale=rules_changed(bid))


@router.post("/api/bids/{bid}/policy/check")
async def check_again(bid: BidDep, ledger: LedgerDep, svc: Svc) -> list[ConflictView]:
    """Ask the company-rules check again over the bid's facts, store its answer, build the bid again and return its conflicts. 400
    when no model key is set, before anything is asked or written."""
    client = svc.models.small()
    if client is None:
        raise BadRequest("No model key is set, so the company rules can't be checked")
    await check_policy_again(bid, client)
    svc.changed(ledger)
    latest = latest_runs(ledger)
    return [conflict_view(svc, ledger, c, latest_run=latest) for c in ledger.state().conflicts]


__all__ = ["router"]
