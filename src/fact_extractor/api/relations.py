"""Relations and groups the build found: reject a relation between two documents, ungroup a group."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..domain.records import rec_list
from ..ledger import Ledger
from .deps import BidDep, LedgerDep, Svc
from .views import fact_views
from .wire import FactView, ReasonIn, RelationDone

router = APIRouter()


def _in_relation(ledger: Ledger, rid: str) -> list[str]:
    return [str(f["fact_id"]) for f in ledger.state().facts if any(r.get("id") == rid for r in rec_list(f.get("relations")))]


def _in_group(ledger: Ledger, gid: str) -> list[str]:
    return [str(f["fact_id"]) for f in ledger.state().facts if f.get("group_id") == gid]


def _facts(ledger: Ledger, ids: list[str]) -> list[FactView]:
    state = ledger.state()
    return fact_views([f for f in (state.get(i) for i in ids) if f is not None])


@router.post("/api/bids/{bid}/relations/{rid}/reject")
async def reject_relation(bid: BidDep, ledger: LedgerDep, svc: Svc, *, rid: str, body: ReasonIn | None = None) -> RelationDone:
    """The relation is skipped when the bid's facts are derived, so the fact it replaced is current again."""
    ids = _in_relation(ledger, rid)
    await asyncio.to_thread(ledger.reject_relation, rid, "ui", (body.reason if body else None) or "")
    svc.summaries.notify_change(ledger)
    return RelationDone(relation_id=rid, facts=_facts(ledger, ids or _in_relation(ledger, rid)))


@router.post("/api/bids/{bid}/groups/{gid}/ungroup")
async def ungroup(bid: BidDep, ledger: LedgerDep, svc: Svc, *, gid: str, body: ReasonIn | None = None) -> RelationDone:
    ids = _in_group(ledger, gid)
    await asyncio.to_thread(ledger.ungroup, gid, "ui", (body.reason if body else None) or "")
    svc.summaries.notify_change(ledger)
    return RelationDone(group_id=gid, facts=_facts(ledger, ids or _in_group(ledger, gid)))
