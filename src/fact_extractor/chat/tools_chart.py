"""The chat's chart tool: a line, bar or Gantt chart of values the facts state, checked and stored (charts.py, DECISIONS 1.18)."""

from __future__ import annotations

from ..domain.records import Rec, items, strs, text
from .args import ChartArgs
from .charts import check_chart, store_chart
from .ctx import Ctx


async def chart_tool(ctx: Ctx, a: ChartArgs) -> Rec:
    """Check and store a chart; tell the model its ID, what was drawn and dropped (with what the facts of a dropped value do
    say), and the marker that shows it."""
    state = ctx.ledger.state()
    disputed = {i for c in state.conflicts if c["status"] == "open" for i in strs(c, "fact_ids")}
    checked = check_chart(a, state.visible(), disputed)
    chart = store_chart(ctx.ledger.bid.paths, checked.chart)
    out: Rec = {"chart_id": text(chart, "id"), "drawn": len(items(chart, "tasks") or items(chart, "points")),
                "dropped": chart["dropped"], "marker": f"[[chart:{text(chart, 'id')}]]"}
    if checked.quoted:
        out["facts_of_dropped"] = {**checked.quoted}
    return out
