"""The developer report of a bid: what each document's reading and each summary used (calls, tokens, dollars)."""

from __future__ import annotations

from fastapi import APIRouter

from ..bid.stored import stored_of
from ..domain.records import Rec, number, recs, sub, text
from ..llm import CHAT, estimate
from ..summaries import stored as summaries_stored
from ..summaries.card_results import read_all as read_cards
from ..bid.manifest import Bid
from .deps import BidDep, Config, LedgerDep, Svc
from .wire import DevReport, blob

router = APIRouter()


def _document_row(d_no: int, doc_id: str, report: Rec, *, model: str) -> Rec:
    """Calls, tokens and estimated dollars of one document's reading, its RELATE calls included. Every call is priced at
    the model the reading recorded, else the server's; None when that model has no known price."""
    reading, relate = recs(report, "calls"), recs(report, "relate_calls")
    model = text(report, "model") or model
    usd: float | None = 0.0
    for c in reading + relate:
        u = sub(c, "usage")
        if not u:
            continue
        one = estimate(CHAT, model, number(u, "input_tokens"), cached_tokens=number(u, "cached_tokens"),
                       output_tokens=number(u, "output_tokens"),
                       cache_write_tokens=number(u, "cache_write_tokens"))
        usd = None if one is None or usd is None else usd + one
    return {"no": d_no, "doc_id": doc_id, "calls": len(reading) + len(relate),
            "input_tokens": sum(number(sub(c, "usage"), "input_tokens") for c in reading + relate),
            "output_tokens": number(report, "output_tokens") + sum(number(sub(c, "usage"), "output_tokens") for c in relate),
            "cost_usd": round(usd, 6) if usd is not None else None, "report": report}


def _summary_rows(bid: Bid) -> tuple[list[Rec], float]:
    saved = sub(summaries_stored.read(bid), "sections")
    rows: list[Rec] = []
    total = 0.0
    for key, section in saved.items():
        cost = sub(section if isinstance(section, dict) else {}, "cost")
        if cost:
            rows.append({"key": key, "generated_at": text(section if isinstance(section, dict) else {}, "generated_at"), **cost})
            usd = cost.get("cost_usd")
            total += float(usd) if isinstance(usd, (int, float)) and not isinstance(usd, bool) else 0.0
    return rows, round(total, 6)


def _card_rows(bid: Bid) -> tuple[list[Rec], float]:
    """What each Overview card's last run cost: the chat's own turn, so the dollars are the turn's."""
    results = read_cards(bid)
    rows: list[Rec] = [{"card": card_id, "written_at": r.finished_at, "reason": r.reason, "cost_usd": round(r.cost, 6), "error": r.error}
                       for card_id, r in results.items()]
    return rows, round(sum(r.cost for r in results.values()), 6)


@router.get("/api/bids/{bid}/report")
async def report(bid: BidDep, ledger: LedgerDep, svc: Svc, *, settings: Config) -> DevReport:
    docs = [(d, stored_of(svc.layout, d)) for d in bid.manifest().documents]
    rows = [_document_row(d.no, d.doc_id, s.report(), model=settings.model) for d, s in docs if s is not None]
    summaries, usd = _summary_rows(bid)
    cards, cards_usd = _card_rows(bid)
    built = ledger.report()
    return DevReport(build=blob(built) if built is not None else None, documents=[blob(r) for r in rows], summaries=[blob(r) for r in summaries],
                     summaries_cost_usd=usd, cards=[blob(r) for r in cards],
                     cards_cost_usd=cards_usd, model=settings.model)
