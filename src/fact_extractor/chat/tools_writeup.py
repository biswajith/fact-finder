"""The chat's summarise tool: a write-up of the bid's facts, checked and stored (summaries/writeup.py, DECISIONS 9.36)."""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..summaries.fingerprint import changes
from ..summaries.writeup import MAX_FACTS, Ask, select, write_up
from .args import SummariseArgs
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog


def checked_asking(visible: Sequence[Rec], doc_no: int | None, fact_ids: Sequence[str] | None) -> None:
    """One way of choosing the facts, and only facts and documents the bid has (the summarise and table tools)."""
    if doc_no is not None and fact_ids:
        raise ToolError("give doc_no or fact_ids, not both")
    known = {text(f, "fact_id") for f in visible}
    unknown = [i for i in dict.fromkeys(fact_ids or ()) if i not in known]
    if unknown:
        raise ToolError(f"no fact {', '.join(unknown[:10])}; give IDs from search or about")
    nos = sorted({n for f in visible if isinstance(n := f.get("doc_no"), int)})
    if doc_no is not None and doc_no not in nos:
        raise ToolError(f"no document {doc_no} has facts; the document numbers are: {', '.join(map(str, nos))}" if nos else
                        "the facts have no document numbers; leave doc_no out")


async def summarise_tool(ctx: Ctx, a: SummariseArgs) -> Rec:
    """Write, check and store a summary; tell the model its ID and its sections, and the marker that shows it."""
    state = ctx.ledger.state()
    visible = state.visible()
    checked_asking(visible, a.doc_no, a.fact_ids)
    facts = select(visible, doc_no=a.doc_no, fact_ids=a.fact_ids or ())
    if not facts:
        raise ToolError("no facts to summarise: find the facts first with search")
    bid = ctx.ledger.bid
    model = InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        out = await write_up(model, bid.paths, Ask(a.about, facts, units_by_no(bid), changes(state, facts)))
    except ValueError as e:
        raise ToolError(f"the summary could not be written: {e}") from e
    sections: list[Json] = [{"heading": text(s, "heading"), "text": text(s, "text"), "checked": bool(s.get("checked"))}
                            for s in recs(out, "sections")]
    result: Rec = {"summary_id": text(out, "id"), "title": text(out, "title"), "sections": sections, "checks": out["checks"],
                   "marker": f"[[summary:{text(out, 'id')}]]"}
    if len(pool(visible, a.doc_no, a.fact_ids)) > MAX_FACTS:
        result["note"] = (f"Only the first {MAX_FACTS} facts were summarised. To cover the rest, call summarise again with "
                          "fact_ids (found with search or about) or doc_no.")
    return result


def pool(visible: Sequence[Rec], doc_no: int | None, fact_ids: Sequence[str] | None) -> list[Rec]:
    """The facts a call asked for, before the cut."""
    if fact_ids:
        wanted = set(fact_ids)
        return [f for f in visible if text(f, "fact_id") in wanted]
    if doc_no is not None:
        return [f for f in visible if f.get("doc_no") == doc_no]
    return list(visible)
