"""The company-rules check of a bid: whether the rules changed since it was checked, and checking again (`bid/policy.py`)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..bid.build import build
from ..bid.policy import check_policy, is_stale
from ..company import RuleBook
from ..domain.records import Rec
from ..ledger import BadRequest
from ..store import read_json_or, write_json
from .conflicts import latest_runs, conflict_view
from .deps import BidDep, LedgerDep, Svc
from .wire import ConflictView, PolicyStatusView

router = APIRouter()


def _stored(bid: BidDep) -> Rec:
    found = read_json_or(bid.paths.policy, {})
    return found if isinstance(found, dict) else {}


@router.get("/api/bids/{bid}/policy")
async def policy_status(bid: BidDep, svc: Svc) -> PolicyStatusView:
    """Whether the company rules on now differ from the ones the bid was last checked against (false when none is on and nothing was
    stored). The Conflicts page says so and offers to check again."""
    return PolicyStatusView(stale=is_stale(_stored(bid), RuleBook(svc.layout).view().rules))


@router.post("/api/bids/{bid}/policy/check")
async def check_again(bid: BidDep, ledger: LedgerDep, svc: Svc) -> list[ConflictView]:
    """Ask the company-rules check again over the bid's facts, store its answer, build the bid again and return its conflicts. 400
    when no model key is set, before anything is asked or written."""
    client = svc.models.small()
    if client is None:
        raise BadRequest("No model key is set, so the company rules can't be checked")
    facts = await asyncio.to_thread(build, bid)
    asked = await check_policy(facts, RuleBook(svc.layout).view().rules, client, stored=_stored(bid))
    with bid.lock:
        write_json(bid.paths.policy, asked)
    await asyncio.to_thread(build, bid)
    svc.changed(ledger)
    latest = latest_runs(ledger)
    return [conflict_view(svc, ledger, c, latest_run=latest) for c in ledger.state().conflicts]


__all__ = ["router"]
