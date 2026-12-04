"""The report under a reply: what the chat changed this turn, and what its plan listed but did not change.

Code builds it from the ledger and the plan, never the model, so it cannot claim a change that was not made. A change is
worded with the row the Changes page shows for it (`Ledger.corrections`), so the two never disagree. The report is stored
on the reply for the interface and is never sent back to the model (`history.model_history` sends the text only)."""

from __future__ import annotations

from ..domain.records import Rec, as_list, text
from .ctx import Ctx
from .guards import unmade
from .plan import Route
from .tools_matrix import rows_of


def _chat_ids(ctx: Ctx) -> set[str]:
    """The IDs of the entries the chat wrote since the turn began. An undo the chat wrote counts for the entry it undoes (that is
    how the Changes page shows a restore); an entry the interface wrote in the same seconds is not the chat's."""
    out: set[str] = set()
    for e in ctx.ledger.log()[ctx.log_start:]:
        if text(e, "source") == "chat":
            out.add(text(e, "target") if e.get("op") == "undo" else text(e, "id"))
    return out


def changed(ctx: Ctx) -> list[Rec]:
    """The Changes page's rows for what the chat changed this turn, newest first as the page lists them."""
    ids = _chat_ids(ctx)
    return [row for row in ctx.ledger.corrections() if text(row, "id") in ids] if ids else []


def not_made(ctx: Ctx, route: Route | None) -> list[Rec]:
    """The changes the plan lists that are still not made, each with its ID and a label: a fact's text, a conflict's title, a
    matrix row's ID as the buyer wrote it."""
    left = unmade(ctx)
    if not left:
        return []
    state = ctx.ledger.state()
    rows = rows_of(ctx) if any(c.op == "matrix" for c in (route.changes if route else [])) else {}
    labels: list[Rec] = []
    for i in left:
        fact, conflict = state.get(i), state.conflict(i)
        label = text(fact, "text") if fact else text(conflict, "title") if conflict else rows.get(i, i)
        labels.append({"id": i, "label": label})
    return labels


def build(ctx: Ctx, route: Route | None) -> Rec | None:
    """`{"changed": [...], "not_made": [...]}`, or None when there is nothing to report."""
    rows, left = changed(ctx), not_made(ctx, route)
    return {"changed": as_list(rows), "not_made": as_list(left)} if rows or left else None
