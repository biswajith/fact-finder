"""The chat's summarise tool: a write-up of the bid's facts, checked and stored (summaries/writeup.py, DECISIONS 1.18)."""

from __future__ import annotations

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..summaries.writeup import Ask, select, write_up
from .args import SummariseArgs
from .ctx import Ctx
from .errors import ToolError


async def summarise_tool(ctx: Ctx, a: SummariseArgs) -> Rec:
    """Write, check and store a summary; tell the model its ID and its sections, and the marker that shows it."""
    facts = select(ctx.ledger.state().visible(), doc_no=a.doc_no, fact_ids=a.fact_ids or ())
    if not facts:
        raise ToolError("no facts to summarise: check doc_no, or find the facts first with search")
    bid = ctx.ledger.bid
    try:
        out = await write_up(ctx.summaries.model, bid.paths, Ask(a.about, facts, units_by_no(bid)))
    except ValueError as e:
        raise ToolError(f"the summary could not be written: {e}") from e
    sections: list[Json] = [{"heading": text(s, "heading"), "text": text(s, "text"), "checked": bool(s.get("checked"))}
                            for s in recs(out, "sections")]
    return {"summary_id": text(out, "id"), "title": text(out, "title"), "sections": sections, "checks": out["checks"],
            "marker": f"[[summary:{text(out, 'id')}]]"}
