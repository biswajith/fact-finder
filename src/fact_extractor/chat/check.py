"""The consistency check of a fact the customer or the chat added or edited, ranked with the chat's own search."""

from __future__ import annotations

from ..domain.records import Rec
from ..ledger import Checker, Ledger
from .log import TurnLog
from .search import ranker


async def check_fact(ledger: Ledger, checker: Checker | None, fact: Rec, *, source: str, tlog: TurnLog | None = None,
                     kind: str = "added", raise_conflicts: bool = True) -> Rec:
    """Check an added or edited fact against the related existing facts (`ledger.consistency`); the ranking is the chat's
    search (`search.ranker`). Returns what the check found, for the caller to report; never raises."""
    if checker is None:
        return {}
    result = await ledger.check(fact, ranker(ledger), source, kind=kind, raise_conflicts=raise_conflicts, checker=checker)
    if tlog is not None:
        tlog.log("consistency_check", fact_id=fact["fact_id"], kind=kind, checked_against=len(result.findings),
                 findings=[{"fact_id": x.fact_id, "probability": round(x.probability, 3)} for x in result.findings],
                 conflicts_raised=[*result.conflict_ids], skipped=result.skipped or None,
                 call=tlog.decisions_call(result.call))
    return result.record()
