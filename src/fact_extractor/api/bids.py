"""The bids: list, create, read, change and delete one."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..bid import details
from ..bid.build import build
from ..bid.manifest import Bid, create_bid, delete_bid, list_bids
from ..domain.categories import CATEGORIES
from ..domain.records import Rec, recs
from ..ledger import BadRequest, Conflict
from ..store import SOURCE_SUFFIXES
from .deps import BidDep, Config, Svc
from .feed import moved_count, reading_of
from .services import Services
from .views import bid_view
from .wire import BidIn, BidPatch, BidSummary, BidView, CategoryLabel, LabelsView, Ok, ReadingView, StatusView

router = APIRouter()


@router.get("/api/status")
async def status(settings: Config) -> StatusView:
    """The model's name and whether a key is set. The key itself never leaves the server."""
    return StatusView(model=settings.model, has_key=settings.has_api_key, runs_folder=str(settings.runs_dir))


@router.get("/api/labels")
async def labels() -> LabelsView:
    """The words and lists the pages show that the server owns: each fact category's name, in order, and the file types
    an upload may have."""
    return LabelsView(categories=[CategoryLabel(code=c, name=name[:1].upper() + name[1:]) for c, name in CATEGORIES.items()],
                      accepted=[*SOURCE_SUFFIXES])


def _moved_line(svc: Services, bid: Bid) -> str:
    """"2 key dates moved by Addendum 2" for the last document issued, when it moved a value; else empty."""
    entries = svc.ledgers.of(bid).document_changes()
    last = entries[-1] if entries else {}
    moved = recs(last, "values")
    return f"{moved_count(moved, key=True)} moved by {last['label']}" if moved else ""


def _status_line(svc: Services, bid: Bid, row: Rec, *, reading: ReadingView | None, conflicts: int | None) -> str:
    if reading is not None:
        return f"Reading {reading.done} of {reading.of} documents"
    if conflicts is None:
        n = row["documents"]
        return "No documents yet" if not n else f"{n} document{'s' if n != 1 else ''}, not read yet"
    if conflicts:
        return f"{conflicts} conflict{'s' if conflicts != 1 else ''} open"
    return _moved_line(svc, bid) or "Read, nothing needs you"


def summary_of(svc: Services, row: Rec) -> BidSummary:
    """One line of the Bids list from the stored manifest, ledger and the running job: no model, no summary rebuilt."""
    bid = Bid(svc.layout, str(row["bid_id"]))
    built = bool(row["run"])
    conflicts = sum(1 for c in svc.ledgers.of(bid).state().conflicts if c["status"] == "open") if built else None
    reading = reading_of(svc, bid)
    state = "reading" if reading is not None else "ready" if built else "documents"
    return BidSummary.model_validate({**row, "open_conflicts": conflicts, "state": state, "reading": reading,
                                      "status_line": _status_line(svc, bid, row, reading=reading, conflicts=conflicts)})


def summaries(svc: Services) -> list[BidSummary]:
    """Every bid's line on the Bids list. Reads every ledger, each under its bid's lock: run it off the event loop."""
    return [summary_of(svc, row) for row in list_bids(svc.layout)]


@router.get("/api/bids")
async def list_all(svc: Svc) -> list[BidSummary]:
    return await asyncio.to_thread(summaries, svc)


@router.post("/api/bids")
async def create(body: BidIn, svc: Svc) -> BidView:
    if not body.name.strip():
        raise BadRequest("name is missing")
    due = details.check_due(body.due)
    return bid_view(create_bid(svc.layout, body.name, body.deal_id.strip(), customer=body.customer, due=due))


@router.get("/api/bids/{bid}")
async def read(bid: BidDep) -> BidView:
    return bid_view(bid)


@router.patch("/api/bids/{bid}")
async def patch(bid: BidDep, body: BidPatch) -> BidView:
    fields: Rec = body.model_dump(exclude_unset=True)
    rebuild = details.update(bid, fields)
    if rebuild and bid.paths.facts.is_file():
        await asyncio.to_thread(build, bid)
    return bid_view(bid)


@router.delete("/api/bids/{bid}")
async def delete(bid: BidDep, svc: Svc) -> Ok:
    if svc.jobs.running(bid.bid_id):
        raise Conflict("the bid is being read: wait for the job to finish")
    await svc.cards.stop(bid)
    await svc.conflict_runs.stop(bid)
    delete_bid(bid)
    return Ok()
