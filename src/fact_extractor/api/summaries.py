"""The summaries of a bid, the timeline of chosen facts, and the overview counts."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from ..domain.records import as_list, items, recs, strs, text
from ..ledger import BadRequest, listing
from ..summaries import SECTIONS
from ..summaries import layout as overview_layout
from .deps import BidDep, LedgerDep, Svc
from ..bid.stored import units_by_no
from .exhibits import row_exhibits
from .wire import (
    CountsView,
    GenerateIn,
    OverviewLayoutIn,
    OverviewLayoutView,
    OverviewView,
    SummariesView,
    TimelineView,
    blob,
)

router = APIRouter()
MAX_TIMELINE = 12  # facts one timeline block may show


@router.get("/api/bids/{bid}/summaries")
async def get_summaries(bid: BidDep, ledger: LedgerDep, svc: Svc) -> SummariesView:
    """The bid's summaries; each row also lists the pictures and tables its facts come from (`exhibits`)."""
    view = svc.summaries.view(ledger)
    state, units = ledger.state(), units_by_no(bid)
    for section in recs(view, "sections"):
        for row in recs(section, "rows"):
            facts = [f for fid in strs(row, "fact_ids") if (f := state.get(fid)) is not None]
            row["exhibits"] = as_list(row_exhibits(facts, units))
    return SummariesView.model_validate(view)


@router.post("/api/bids/{bid}/summaries/generate")
async def generate(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: GenerateIn | None = None) -> SummariesView:
    """Queue the named sections (all when none are named) to be written again; they are rewritten in the background."""
    keys = body.sections if body else None
    known = [s.key for s in SECTIONS]
    bad = [k for k in keys or [] if k not in known]
    if bad:
        raise BadRequest(f"unknown section {bad[0]}; sections: {', '.join(known)}")
    svc.summaries.generate(ledger, keys or None)
    return SummariesView.model_validate({"sections": svc.summaries.sections(ledger), "updating": True})


@router.get("/api/bids/{bid}/timeline")
async def timeline(bid: BidDep, ledger: LedgerDep, fact_ids: str = "") -> TimelineView:
    """The named facts as dated rows in time order. The dates are read from the facts' own text."""
    ids = list(dict.fromkeys(i.strip() for i in fact_ids.split(",") if i.strip()))
    if not ids or len(ids) > MAX_TIMELINE:
        raise BadRequest(f"fact_ids must name 1 to {MAX_TIMELINE} facts")
    state = ledger.state()
    found = [f for f in (state.get(i) for i in ids) if f is not None and not f["deleted"]]
    return TimelineView(rows=[blob(r) for r in listing.timeline(found)])


# The counts the Overview's tiles show for one view of the facts (the cards come from the summaries, the conflicts from the
# conflicts list). The fact list only counts by category, so the counts by flag are made here.
@router.get("/api/bids/{bid}/overview")
async def overview(bid: BidDep, ledger: LedgerDep, view: Annotated[Literal["All", "Bid", "After award"], Query()] = "All") -> OverviewView:
    everything = ledger.state().visible()
    facts = [f for f in everything if listing.in_view(f, view)]
    flagged = Counter(flag for f in facts for flag in items(f, "flags"))
    return OverviewView(
        overview=blob(listing.overview(facts)),
        counts=CountsView(needs_review=sum(text(f, "status") == "needs_review" for f in facts),
                          conflicts=sum(text(f, "status") == "conflict" for f in facts),
                          risk=flagged["risk"], mandatory=flagged["mandatory"], unclear=flagged["unclear"]),
        by_category=dict(Counter(text(f, "category") for f in facts)),
        has_post_award=any(listing.is_post_award(f) for f in everything), views=list(listing.VIEWS))


# How the bid's Overview is laid out. A bid with no layout of its own gets the default (saved is false).
@router.get("/api/bids/{bid}/overview/layout")
async def get_layout(bid: BidDep) -> OverviewLayoutView:
    return OverviewLayoutView.model_validate(overview_layout.read(bid.paths))


@router.put("/api/bids/{bid}/overview/layout")
async def put_layout(bid: BidDep, body: OverviewLayoutIn) -> OverviewLayoutView:
    cards = [c.model_dump() for c in body.cards]
    return OverviewLayoutView.model_validate(overview_layout.save(bid.paths, cards, body.hidden))


@router.delete("/api/bids/{bid}/overview/layout")
async def reset_layout(bid: BidDep) -> OverviewLayoutView:
    return OverviewLayoutView.model_validate(overview_layout.reset(bid.paths))
