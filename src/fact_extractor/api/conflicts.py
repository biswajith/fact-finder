"""The conflicts of a bid, from every origin: list, answer (several picks and/or own words, checked for clashes first), reopen."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..domain import words
from ..domain.records import Rec, rec_list, sub, text
from ..ledger import BadRequest, Ledger
from ..ledger.clash import Clash, all_clashes, checked_picks, clash_sentence, exclusive
from ..ledger.entries import picks
from ..ledger.voices import sources
from .deps import BidDep, LedgerDep, Svc
from .wire import AnswerIn, ClashRefusal, ClashView, ConflictView

router = APIRouter()


def _clash_view(c: Clash) -> ClashView:
    return ClashView(a=c.a, b=c.b, why=c.why, reason=words.clash_reason(c.why))


def conflict_view(ledger: Ledger, c: Rec) -> ConflictView:
    """A conflict with who said each of its facts, the facts as the card quotes them, and what cannot be picked together."""
    voices = ledger.voices(c)
    latest = sub(c, "resolution") or sub(c, "asked")
    return ConflictView.model_validate({**c, "voices": voices, "sources": sources(voices, ledger.state()),
                                        "clashes": [_clash_view(x).model_dump() for x in all_clashes(c)], "exclusive": exclusive(c),
                                        "picks": picks(latest)})


@router.get("/api/bids/{bid}/conflicts")
async def list_conflicts(bid: BidDep, ledger: LedgerDep) -> list[ConflictView]:
    return [conflict_view(ledger, c) for c in ledger.state().conflicts]


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/answer", response_model=ConflictView,
             responses={409: {"model": ClashRefusal}})
async def answer(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str, body: AnswerIn) -> ConflictView | JSONResponse:
    """Answer with several options and/or own words. 400: nothing given, an unknown or repeated option, "Ask the buyer"
    with others. 409: options that clash (the pairs and their reasons come back; nothing is written) or a conflict already
    resolved."""
    c = ledger.state().conflict(conflict_id)
    if c is not None and c["status"] != "resolved":
        found = checked_picks(c, body.options)
        if found:
            sentence = "these answers cannot be given together: " + clash_sentence(c, found)
            return JSONResponse(ClashRefusal(detail=sentence, clashes=[_clash_view(x) for x in found]).model_dump(),
                                status_code=409)
    done = ledger.resolve(conflict_id, None, body.text, options=body.options, source="ui")
    svc.holder.notify_change(ledger)
    return conflict_view(ledger, done)


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/reopen")
async def reopen(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str) -> ConflictView:
    c = ledger.reopen(conflict_id, source="ui")
    svc.holder.notify_change(ledger)
    return conflict_view(ledger, c)
