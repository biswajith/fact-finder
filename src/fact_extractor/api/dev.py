"""The developer report of a bid: what each document's reading and each summary used (calls, tokens, dollars)."""

from __future__ import annotations

from fastapi import APIRouter

from ..bid.stored import stored_of
from ..domain.records import Rec, number, recs, sub, text
from ..summaries import stored as summaries_stored
from ..bid.manifest import Bid
from .deps import BidDep, LedgerDep, Svc
from .wire import DevReport, blob

router = APIRouter()


def _document_row(d_no: int, doc_id: str, report: Rec) -> Rec:
    calls = recs(report, "calls")
    return {"no": d_no, "doc_id": doc_id, "calls": len(calls),
            "input_tokens": sum(number(sub(c, "usage"), "input_tokens") for c in calls),
            "output_tokens": number(report, "output_tokens"), "report": report}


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


@router.get("/api/bids/{bid}/report")
async def report(bid: BidDep, ledger: LedgerDep, svc: Svc) -> DevReport:
    docs = [(d, stored_of(svc.layout, d)) for d in bid.manifest().documents]
    rows = [_document_row(d.no, d.doc_id, s.report()) for d, s in docs if s is not None]
    summaries, usd = _summary_rows(bid)
    built = ledger.report()
    return DevReport(build=blob(built) if built is not None else None, documents=[blob(r) for r in rows], summaries=[blob(r) for r in summaries],
                     summaries_cost_usd=usd)
