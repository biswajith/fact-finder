"""The bids: list, create, read, change and delete one."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..bid import details
from ..bid.build import build
from ..bid.manifest import create_bid, delete_bid, list_bids
from ..domain.records import Rec
from ..ledger import BadRequest, Conflict
from .deps import BidDep, Config, Svc
from .views import bid_view
from .wire import BidIn, BidPatch, BidSummary, BidView, Ok, StatusView

router = APIRouter()


@router.get("/api/status")
async def status(settings: Config) -> StatusView:
    """The model's name and whether a key is set. The key itself never leaves the server."""
    return StatusView(model=settings.model, has_key=settings.has_api_key, runs_folder=str(settings.runs_dir))


@router.get("/api/bids")
async def list_all(svc: Svc) -> list[BidSummary]:
    return [BidSummary.model_validate(row) for row in list_bids(svc.layout)]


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
    delete_bid(bid)
    return Ok()
