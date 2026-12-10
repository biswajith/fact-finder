"""The Overview of a bid: the counts its tiles show, how its cards are laid out, and the timeline of chosen facts. The cards
themselves are `cards.py`'s."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from ..bid.manifest import Bid
from ..domain.records import items, text
from ..ledger import BadRequest, listing
from ..summaries import arrange_ops, arrangement, card_results
from ..summaries import layout as overview_layout
from ..summaries.widgets import card_ids
from .deps import BidDep, LedgerDep
from .wire import (
    CountsView,
    OverviewLayoutIn,
    OverviewLayoutView,
    OverviewView,
    TimelineRowView,
    TimelineView,
)

router = APIRouter()
MAX_TIMELINE = 12  # facts one timeline block may show


def _title(bid: Bid, card_id: str) -> str:
    found = card_results.card_of(bid, card_id)
    return found.title if found is not None else card_id


@router.get("/api/bids/{bid}/timeline")
async def timeline(bid: BidDep, ledger: LedgerDep, fact_ids: str = "") -> TimelineView:
    """The named facts as dated rows in time order, by the current value where a fact's keyed value was changed."""
    ids = list(dict.fromkeys(i.strip() for i in fact_ids.split(",") if i.strip()))
    if not ids or len(ids) > MAX_TIMELINE:
        raise BadRequest(f"fact_ids must name 1 to {MAX_TIMELINE} facts")
    state = ledger.state()
    found = [f for f in (state.get(i) for i in ids) if f is not None and not f["deleted"]]
    return TimelineView(rows=[TimelineRowView.model_validate(r) for r in listing.timeline(found)])


# The counts the Overview's tiles show for one view of the facts (the cards come from `cards.py`, the conflicts from the
# conflicts list). The fact list only counts by category, so the counts by flag are made here.
@router.get("/api/bids/{bid}/overview")
async def overview(bid: BidDep, ledger: LedgerDep, view: Annotated[Literal["All", "Bid", "After award"], Query()] = "All") -> OverviewView:
    facts = [f for f in ledger.state().visible() if listing.in_view(f, view)]
    flagged = Counter(flag for f in facts for flag in items(f, "flags"))
    return OverviewView(
        counts=CountsView(needs_review=sum(text(f, "status") == "needs_review" for f in facts),
                          conflicts=sum(text(f, "status") == "conflict" for f in facts),
                          risk=flagged["risk"], mandatory=flagged["mandatory"], unclear=flagged["unclear"]),
        by_category=dict(Counter(text(f, "category") for f in facts)))


# How the bid's Overview is laid out, its widgets among the cards. A bid with no layout of its own gets the default (saved
# is false).
@router.get("/api/bids/{bid}/overview/layout")
async def get_layout(bid: BidDep) -> OverviewLayoutView:
    return OverviewLayoutView.model_validate(overview_layout.read(bid.paths, card_ids(bid)))


# Saving: a layout that differs from the stored one is kept as an `overview` entry (before and after) so the Changes page lists it
# with Undo; an identical one logs nothing.
@router.put("/api/bids/{bid}/overview/layout")
async def put_layout(bid: BidDep, ledger: LedgerDep, body: OverviewLayoutIn) -> OverviewLayoutView:
    kept = [k for k in arrangement.locked(bid) if k in body.hidden]
    if kept:
        raise BadRequest(f"{', '.join(_title(bid, k) for k in kept)} must stay shown on an Overview the assistant laid out: show the standard Overview if you need it hidden")
    now = overview_layout.read(bid.paths, card_ids(bid))
    saved = overview_layout.save(bid.paths, body.columns, body.hidden, widgets=card_ids(bid))
    if (saved["columns"], saved["hidden"]) != (now["columns"], now["hidden"]):  # Done with nothing moved arranges nothing (DECISIONS 10.11)
        arrangement.mark_arranged(bid)  # only a bid the assistant laid out has a sidecar: the planner only suggests from here
        if (record := arrange_ops.arranged(bid, now, saved)) is not None:
            ledger.change_overview(record, source="ui")
    return OverviewLayoutView.model_validate(saved)


@router.delete("/api/bids/{bid}/overview/layout")
async def reset_layout(bid: BidDep) -> OverviewLayoutView:
    bid.paths.overview_plan.unlink(missing_ok=True)  # the assistant's arrangement goes too: the bid is like any other again
    return OverviewLayoutView.model_validate(overview_layout.reset(bid.paths, card_ids(bid)))
