"""The Overview's cards (docs/archive/plan-f-items.md, F6-F8): list them with where each answer stands, add one (a title and a prompt), change
a card's prompt, delete an added card, write one or all by hand, and watch the cards being written (a stream).

A card is a prompt the card runner (`chat/card_runner.py`) writes with a headless chat turn. Nothing here calls a model: routes that
ask for a write queue it and answer at once; the page polls the list while `busy`, or opens the stream. The outline card is a mirror,
built from the bid's latest outline and never written."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..bid.manifest import Bid
from ..chat.card_state import NOT_WRITTEN, STALE, document_marks, facts_by_id, freshness
from ..domain.records import Rec, items, recs, text
from ..ledger import BadRequest, Ledger, NotFound
from ..matrix import MatrixService
from ..outline import changed_since, latest_outline
from ..summaries import arrange_ops
from ..summaries import card_results as cr
from ..summaries.card_defs import SYSTEM_IDS, CardDef
from .deps import BidDep, LedgerDep, Svc
from .services import Services
from .wire import Ok
from .wire_cards import CardIn, CardOutlineView, CardPatch, CardsQueued, CardsView, CardView

router = APIRouter()


def _outline_view(svc: Services, bid: Bid, ledger: Ledger) -> CardOutlineView:
    """The mirror card: the latest outline's parts and when it was made, stale when the bid changed since (its `built_from`)."""
    found = latest_outline(bid.paths)
    if found is None:
        return CardOutlineView(state="missing", outline_id="", made="", parts=[])
    view = MatrixService(svc.holder.model).view(ledger)
    stale = changed_since(ledger, view, found)
    parts = [{"key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
              "items": len(items(p, "items"))} for p in recs(found, "parts")]
    return CardOutlineView.model_validate({"state": "stale" if stale else "done", "outline_id": text(found, "id"),
                                           "made": text(found, "created"), "parts": parts})


@dataclass(frozen=True)
class _Listing:
    """What the cards of a bid are read against: the bid as it is now."""

    svc: Services
    bid: Bid
    ledger: Ledger
    results: dict[str, cr.CardResult]
    facts: dict[str, Rec]
    docs: list[str]

    @classmethod
    def of(cls, svc: Services, bid: Bid, ledger: Ledger) -> _Listing:
        return cls(svc, bid, ledger, cr.read_all(bid), facts_by_id(ledger), document_marks(bid))

    def view(self, card: CardDef) -> CardView:
        result = self.results.get(card.id)
        waiting = self.svc.cards.status(self.bid, card.id)
        fresh = freshness(card, result, facts=self.facts, documents=self.docs) if card.runs else None
        state = waiting[0] if waiting else (fresh.state if fresh else NOT_WRITTEN)
        return CardView.model_validate({
            "id": card.id, "title": card.title, "kind": card.kind, "version": card.version, "prompt": card.prompt,
            "edited": card.id in SYSTEM_IDS and bool(cr.prompt_override(self.bid, card.id)), "state": state,
            "why_stale": list(fresh.why) if fresh and fresh.state == STALE else [], **_written(result),
            "reason": waiting[1] if waiting else "",
            "outline": _outline_view(self.svc, self.bid, self.ledger) if not card.runs else None})


def _written(result: cr.CardResult | None) -> Rec:
    """The parts of a card's view that come from its stored result: nothing for a card with none."""
    if result is None:
        return {"answer": "", "cited": [], "unchecked": [], "cost": 0.0, "written_at": "", "written_reason": "", "error": "",
                "conflict_id": "", "conflict_title": ""}
    return {"answer": result.answer, "cited": list(result.cited), "unchecked": list(result.unchecked), "cost": result.cost,
            "written_at": result.finished_at, "written_reason": result.reason, "error": result.error,
            "conflict_id": result.conflict_id, "conflict_title": result.conflict_title}


def _views(svc: Services, bid: Bid, ledger: Ledger, *, ids: list[str] | None = None) -> list[CardView]:
    now = _Listing.of(svc, bid, ledger)
    return [now.view(c) for c in cr.cards_of(bid) if ids is None or c.id in ids]


def _one(svc: Services, bid: Bid, ledger: Ledger, *, card_id: str) -> CardView:
    return _views(svc, bid, ledger, ids=[card_id])[0]


def _card(bid: Bid, card_id: str) -> CardDef:
    found = cr.card_of(bid, card_id)
    if found is None:
        raise NotFound(f"no card {card_id}")
    return found


@router.get("/api/bids/{bid}/cards")
async def list_cards(bid: BidDep, ledger: LedgerDep, svc: Svc) -> CardsView:
    """Every card of the bid, each with where its answer stands: not written, queued, running, done, failed, or stale (with why). The
    answer is the chat's markdown; `cited` are the facts it rests on and `unchecked` the prose lines with a figure no fact states."""
    return CardsView(cards=_views(svc, bid, ledger), busy=svc.cards.busy(bid))


@router.post("/api/bids/{bid}/cards")
async def add_card(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: CardIn) -> CardView:
    """Add a card of the reader's own (a title and a prompt) and write it."""
    card = cr.add_card(bid, body.title, body.prompt)
    svc.cards.queue(bid, [card.id], "added")
    return _one(svc, bid, ledger, card_id=card.id)


def _change(bid: Bid, ledger: Ledger, card: CardDef, *, body: CardPatch) -> None:
    """Store the new title and prompt. A prompt that is new to the card is a change the ledger keeps (the earlier wording, for Undo);
    the wording the card has already is stored again and logs nothing."""
    if body.prompt is not None and body.prompt.strip() != card.prompt:
        ledger.change_overview(arrange_ops.edit_prompt(bid, card.id, body.prompt), source="ui")
        body = CardPatch(title=body.title)
    if card.id not in SYSTEM_IDS:
        cr.edit_card(bid, card.id, title=body.title, prompt=body.prompt)
    elif body.prompt is not None:
        cr.set_prompt(bid, card.id, body.prompt)


@router.patch("/api/bids/{bid}/cards/{card_id}")
async def edit_card(bid: BidDep, ledger: LedgerDep, svc: Svc, *, card_id: str, body: CardPatch) -> CardView:
    """Change a card's prompt, and write it again. An added card's title can change too; a system card keeps its title and runs on the bid's
    own wording of the prompt (`reset` goes back to the shipped one). The outline card has none."""
    card = _card(bid, card_id)
    if not card.runs:
        raise BadRequest(f"card {card_id!r} is drawn from the latest outline and has no prompt")
    if body.prompt is None and body.title is None:
        raise BadRequest("send a title or a prompt to change")
    if card_id in SYSTEM_IDS and body.title is not None:
        raise BadRequest(f"a system card's title cannot change; card {card_id!r} keeps {card.title!r}")
    _change(bid, ledger, card, body=body)
    if body.prompt is not None:
        svc.cards.queue(bid, [card_id], "prompt_edited")
    svc.changed(ledger)
    return _one(svc, bid, ledger, card_id=card_id)


@router.post("/api/bids/{bid}/cards/{card_id}/reset")
async def reset_card(bid: BidDep, ledger: LedgerDep, svc: Svc, *, card_id: str) -> CardView:
    """Go back to the shipped prompt of a system card (and write it again when the bid had its own wording)."""
    _card(bid, card_id)
    if card_id not in SYSTEM_IDS:
        raise BadRequest(f"only a system card ({', '.join(SYSTEM_IDS)}) has a shipped prompt to go back to; {card_id!r} is not one")
    if cr.prompt_override(bid, card_id):
        ledger.change_overview(arrange_ops.reset_prompt(bid, card_id), source="ui")
        svc.cards.queue(bid, [card_id], "prompt_edited")
        svc.changed(ledger)
    return _one(svc, bid, ledger, card_id=card_id)


@router.delete("/api/bids/{bid}/cards/{card_id}")
async def delete_card(bid: BidDep, svc: Svc, *, card_id: str) -> Ok:
    """Delete an added card and what was written for it (stops it when it is being written). A system card has Hide, not Delete."""
    _card(bid, card_id)
    await svc.cards.stop_card(bid, card_id)
    cr.delete_card(bid, card_id)
    return Ok()


@router.post("/api/bids/{bid}/cards/write")
async def write_all(bid: BidDep, svc: Svc) -> CardsQueued:
    """Write by hand every card that has no answer, a failed one or a stale one (a fresh answer is left alone)."""
    ids = list(svc.cards.missing_or_stale(bid))
    return CardsQueued(queued=svc.cards.queue(bid, ids, "by_hand"))


@router.post("/api/bids/{bid}/cards/{card_id}/write")
async def write_card(bid: BidDep, svc: Svc, *, card_id: str) -> CardsQueued:
    """Write one card again, by hand, even when its answer is fresh. 400 for the outline card."""
    _card(bid, card_id)
    return CardsQueued(queued=svc.cards.queue(bid, [card_id], "by_hand"))


def _sse(event: Rec | None) -> str:
    return ": keep-alive\n\n" if event is None else f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def _stream(svc: Services, bid: Bid) -> AsyncIterator[str]:
    async for event in svc.cards.watch(bid):
        yield _sse(event)


@router.get("/api/bids/{bid}/overview/stream")
async def stream(bid: BidDep, svc: Svc) -> StreamingResponse:
    """The cards being written, as a `text/event-stream`. First what the page missed: for each queued or running card a
    `{"type": "card", "card_id", "state", "reason"}` and, for a running one, every event of its run so far; then each change and each
    event as it happens, as `{"type": "event", "card_id", "run_id", "event": <the chat's stream event>}`, folded with the chat's own
    reducer. A card ending sends `{"type": "card", "state": "done" | "failed"}`. The stream ends when no card is queued or running (also
    at once when none is), so a page opens it when the card list says `busy`."""
    return StreamingResponse(_stream(svc, bid), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

