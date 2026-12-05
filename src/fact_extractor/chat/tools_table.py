"""The chat's table tool: one row for each item, each row's figures checked against the facts it cites, stored (summaries/table.py,
docs/archive/widget-table-plan.md)."""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..summaries.fingerprint import changes
from ..summaries.table import write_table
from ..summaries.widgets import MAX_COLUMN, MAX_COLUMNS, MIN_COLUMNS
from ..summaries.writeup import MAX_FACTS, Ask, select
from .args import TableArgs
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog
from .tools_writeup import checked_asking, pool

LISTED = 20  # uncovered facts told to the model; the rest are counted
SOURCE_NAMES = {"source", "sources", "fact", "facts", "fact ids", "citation", "citations"}  # the table draws its own


def checked_columns(columns: Sequence[str]) -> list[str]:
    """The column names as the model gave them, or a ToolError that names what is wrong and the limit. Nothing is cut or merged."""
    if not MIN_COLUMNS <= len(columns) <= MAX_COLUMNS:
        raise ToolError(f"columns: give {MIN_COLUMNS} to {MAX_COLUMNS} column names, not {len(columns)}")
    for name in columns:
        if not name.strip():
            raise ToolError("columns: a column name is empty; every column needs a name")
        if len(name.strip()) > MAX_COLUMN:
            raise ToolError(f"columns: {name.strip()[:20]}... is {len(name.strip())} characters; a column name is at most {MAX_COLUMN}")
    names = [c.strip() for c in columns]
    sources = [n for n in names if n.casefold() in SOURCE_NAMES]
    if sources:
        raise ToolError(f"columns: leave out {sources[0]}; every row already shows the facts it cites as its source")
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ToolError(f"columns: {', '.join(repeated)} is given more than once; every column name must be different")
    return names


async def table_tool(ctx: Ctx, a: TableArgs) -> Rec:
    """Write, check and store a table; tell the model its ID, how many rows held up and were dropped, which facts no row
    cites, and the marker that shows it. The rows themselves are not sent back: the customer sees the stored table."""
    columns = checked_columns(a.columns)
    if a.doc_no is None and not a.fact_ids:
        raise ToolError("a table needs the facts it is made from: give fact_ids (found first with search or about) or doc_no")
    state = ctx.ledger.state()
    visible = state.visible()
    checked_asking(visible, a.doc_no, a.fact_ids)
    facts = select(visible, doc_no=a.doc_no, fact_ids=a.fact_ids or ())
    if not facts:
        raise ToolError("no facts to tabulate: find the facts first with search")
    bid = ctx.ledger.bid
    model = InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        out = await write_table(model, bid.paths, Ask(a.about, facts, units_by_no(bid), changes(state, facts)), columns=columns)
    except ValueError as e:
        raise ToolError(f"the table could not be written: {e}") from e
    left = recs(out, "uncovered")
    listed: list[Json] = [{"fact_id": text(f, "fact_id"), "text": text(f, "text")} for f in left[:LISTED]]
    checks = out["checks"]
    result: Rec = {"table_id": text(out, "id"), "title": text(out, "title"), "columns": out["columns"],
                   "rows": len(recs(out, "rows")), "dropped": checks["dropped"] if isinstance(checks, dict) else 0,
                   "uncovered": listed, "marker": f"[[table:{text(out, 'id')}]]"}
    if len(left) > LISTED:
        result["uncovered_more"] = len(left) - LISTED
    if len(pool(visible, a.doc_no, a.fact_ids)) > MAX_FACTS:
        result["note"] = (f"Only the first {MAX_FACTS} facts were tabulated. To cover the rest, call table again with "
                          "fact_ids (found with search or about) or doc_no.")
    return result
