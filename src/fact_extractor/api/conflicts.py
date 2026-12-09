"""The conflicts of a bid, from every origin: list, resolve (choose an option or answer in your own words), answer (several
picks, checked for clashes first), reopen."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..domain import words
from ..domain.records import Rec, rec_list, sub, text
from ..ledger import BadRequest, Ledger
from ..ledger.clash import Clash, all_clashes, clashes, exclusive
from ..ledger.entries import picks
from .deps import BidDep, LedgerDep, Svc
from .wire import AnswerIn, ClashRefusal, ClashView, ConflictView, ResolveIn

router = APIRouter()


def _page(fact: Rec) -> str:
    """The page of a fact's first citation, as the document numbers it; "" for a fact with no citation."""
    cites = rec_list(fact.get("citations"))
    if not cites:
        return ""
    page = cites[0].get("page")
    return text(cites[0], "page_label") or (str(page) if isinstance(page, int) else "")


def _clash_view(c: Clash) -> ClashView:
    return ClashView(a=c.a, b=c.b, why=c.why, reason=words.clash_reason(c.why))


def _sources(ledger: Ledger, voices: list[Rec]) -> list[Rec]:
    """For each fact of the conflict still in the bid: its document, page, quoted text and who said it."""
    out: list[Rec] = []
    for v in voices:
        fact = ledger.state().get(text(v, "fact_id"))
        if fact is not None:
            out.append({"fact_id": v["fact_id"], "doc_no": v["doc_no"], "doc_label": v["doc_label"], "page": _page(fact),
                        "text": text(fact, "text"), "said": v["said"]})
    return out


def conflict_view(ledger: Ledger, c: Rec) -> ConflictView:
    """A conflict with who said each of its facts, the facts as the card quotes them, and what cannot be picked together."""
    voices = ledger.voices(c)
    latest = sub(c, "resolution") or sub(c, "asked")
    return ConflictView.model_validate({**c, "voices": voices, "sources": _sources(ledger, voices),
                                        "clashes": [_clash_view(x).model_dump() for x in all_clashes(c)], "exclusive": exclusive(c),
                                        "picks": picks(latest)})


@router.get("/api/bids/{bid}/conflicts")
async def list_conflicts(bid: BidDep, ledger: LedgerDep) -> list[ConflictView]:
    return [conflict_view(ledger, c) for c in ledger.state().conflicts]


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/resolve")
async def resolve(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str, body: ResolveIn) -> ConflictView:
    c = ledger.resolve(conflict_id, body.option, body.text, source="ui")
    svc.summaries.notify_change(ledger)
    return conflict_view(ledger, c)


def _refuse_ask_with_others(c: Rec, options: list[int]) -> None:
    alone = [i for i in exclusive(c) if i in options]
    if alone and len(options) > 1:
        label = text(rec_list(c.get("options"))[alone[0]], "label")
        raise BadRequest(f'"{label}" stands alone: send it without the other options')


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/answer", response_model=ConflictView,
             responses={409: {"model": ClashRefusal}})
async def answer(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str, body: AnswerIn) -> ConflictView | JSONResponse:
    """Answer with several options and/or own words. 400: nothing given, an unknown or repeated option, "Ask the buyer"
    with others. 409: options that clash (the pairs and their reasons come back; nothing is written) or a conflict already
    resolved."""
    c = ledger.state().conflict(conflict_id)
    if c is not None and c["status"] != "resolved":
        count = len(rec_list(c.get("options")))
        if any(not 0 <= i < count for i in body.options):
            raise BadRequest(f"option must be between 0 and {count - 1}")
        if len(set(body.options)) != len(body.options):
            raise BadRequest("an option was given twice")
        _refuse_ask_with_others(c, body.options)
        found = clashes(c, body.options)
        if found:
            labels = rec_list(c.get("options"))
            sentence = "these answers cannot be given together: " + "; ".join(
                f"{text(labels[x.a], 'label')} and {text(labels[x.b], 'label')} ({words.clash_reason(x.why)})" for x in found)
            return JSONResponse(ClashRefusal(detail=sentence, clashes=[_clash_view(x) for x in found]).model_dump(),
                                status_code=409)
    done = ledger.resolve(conflict_id, None, body.text, options=body.options, source="ui")
    svc.summaries.notify_change(ledger)
    return conflict_view(ledger, done)


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/reopen")
async def reopen(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str) -> ConflictView:
    c = ledger.reopen(conflict_id, source="ui")
    svc.summaries.notify_change(ledger)
    return conflict_view(ledger, c)
