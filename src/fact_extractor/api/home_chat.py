"""The chat of the Bids page: one conversation over 0 to 5 bids, read only. The stream is the bid chat's (`chat.py`)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..bid.manifest import Bid, list_bids
from ..chat.home import MAX_CONTEXT, HomeAgent, HomeBid, HomeStore, home_chat
from ..ledger import BadRequest, Conflict, Ledger, NotFound
from ..summaries import SummaryService
from .chat import sse
from .deps import BID_ID, Config, Svc
from .services import Services
from .wire import HomeChatIn, HomeMessageView, Ok

router = APIRouter()


def _bid(svc: Services, bid_id: str) -> Bid:
    """The bid, or a 404; the ID is checked before it makes a path."""
    found = Bid(svc.layout, bid_id) if BID_ID.match(bid_id) else None
    if found is None or not found.exists():
        raise NotFound(f"no bid {bid_id}")
    return found


def being_read(svc: Services, bid: Bid) -> bool:
    """A reading job of the bid is running, or one of its documents is still extracting."""
    return svc.jobs.running(bid.bid_id) or any(d.status == "extracting" for d in bid.manifest().documents)


def _checked(svc: Services, body: HomeChatIn) -> str:
    """The message, once the message and the bids it is about are checked: 400, then 404 for an unknown bid, then 409 for one being read."""
    message = body.message.strip()
    if not message:
        raise BadRequest("message must not be empty")
    if len(set(body.context)) != len(body.context):
        raise BadRequest("a bid may be named only once in the context")
    if len(body.context) > MAX_CONTEXT:
        raise BadRequest(f"the context may name at most {MAX_CONTEXT} bids")
    bids = [_bid(svc, i) for i in body.context]
    for bid in bids:
        if being_read(svc, bid):
            raise Conflict(f"{bid.manifest().name} is still being read")
    return message


def _agent(svc: Services, settings: Config) -> HomeAgent:
    def ledger_of(bid_id: str) -> Ledger:
        return svc.ledgers.of(_bid(svc, bid_id))

    def summaries_of(_bid_id: str) -> SummaryService:
        return svc.summaries

    def reading(bid_id: str) -> bool:
        return being_read(svc, _bid(svc, bid_id))

    def all_bids() -> list[HomeBid]:
        return [HomeBid(str(r["bid_id"]), str(r["name"]), str(r["customer"]), r["due"] if isinstance(r["due"], str) else None,
                        int(str(r["documents"])), int(str(r["facts"]))) for r in list_bids(svc.layout)]

    return HomeAgent(HomeStore(svc.layout), svc.chat, ledger_of, summaries_of, reading, all_bids, svc.checker, settings, svc.vectors)


@router.get("/api/chat")
async def get_home_chat(svc: Svc) -> list[HomeMessageView]:
    return [HomeMessageView.model_validate(m) for m in HomeStore(svc.layout).messages()]


@router.delete("/api/chat")
async def clear_home_chat(svc: Svc) -> Ok:
    HomeStore(svc.layout).clear()
    return Ok()


async def _events(agent: HomeAgent, message: str, context: list[str]) -> AsyncIterator[str]:
    async for ev in home_chat(agent, message, context):
        yield sse(ev)


@router.post("/api/chat")
async def post_home_chat(svc: Svc, settings: Config, body: HomeChatIn) -> StreamingResponse:
    """One message of the Bids page; `context` names the bids it is about (at most 5, each once; none: a question about all of them).
    The reply is a `text/event-stream` of the bid chat's events (text, tool, progress, error, done), read only. 400 for an empty
    message or a bad context, 404 for an unknown bid, 409 for a bid still being read."""
    message = _checked(svc, body)
    return StreamingResponse(_events(_agent(svc, settings), message, body.context), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
