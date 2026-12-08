"""The Overview's layout in the chat: read the cards, and hide, show, move or add one. Each change is made by
`summaries/arrange_ops.py`, as the page's are, and is kept as an `overview` entry of the ledger, so it is a row on the Changes
page with Undo. Changing it asks nothing of the plan (it is cheap and undone in one click); adding a card from a description
asks the model once (DEFINE) and queues the card to be written in the background."""

from __future__ import annotations

from ..domain.records import Rec, items, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Conflict, NotFound
from ..summaries import arrange_ops, arrangement
from ..summaries import layout as L
from ..summaries import widgets as w
from ..summaries.define import define
from ..summaries.sections import BY_KEY
from .args import ChangeOverviewArgs, GetOverviewArgs
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog

UNDO_NOTE = "It is a change on the Changes page, where the customer can undo it."
NOT_HERE = "Adding a card is not available here: the Overview's widgets are not connected to this chat."


def _origin(card: str, widgets: dict[str, Rec]) -> str:
    if card not in widgets:
        return "built-in"
    d = widgets[card]
    return "library" if text(d, "origin") == "library" else "assistant" if text(d, "planned") else "reader"


def _title(card: str, widgets: dict[str, Rec]) -> str:
    return BY_KEY[card].title if card in BY_KEY else text(widgets[card], "title")


async def get_overview_tool(ctx: Ctx, a: GetOverviewArgs) -> Rec:
    bid = ctx.ledger.bid
    widgets = {text(d, "id"): d for d in w.on_bid(bid)}
    now = L.read(bid.paths, list(widgets))
    columns = [strs({"c": c}, "c") for c in items(now, "columns")]
    always = arrangement.locked(bid)
    cards: list[Json] = []
    for col, keys in enumerate(columns):
        for at, key in enumerate(keys):
            cards.append({"key": key, "title": _title(key, widgets), "shown": True, "column": "right" if col else "left",
                          "position": at + 1, "always_shown": key in always, "origin": _origin(key, widgets)})
    hidden = strs(now, "hidden")
    cards += [{"key": k, "title": _title(k, widgets), "shown": False, "always_shown": k in always, "origin": _origin(k, widgets)}
              for k in hidden]
    facts = ctx.ledger.state().facts
    library: list[Json] = [{"widget_id": text(d, "id"), "title": text(d, "title"), "on_overview": text(d, "id") in widgets,
                "facts": len(w.select(w.scope_of(d.get("scope")), facts))} for d in w.read_library(bid.layout)]
    out: Rec = {"cards": cards, "library": library}
    if always:
        out["note"] = (f"The assistant laid this Overview out: {', '.join(_title(k, widgets) for k in always)} are always shown "
                       "and cannot be hidden.")
    return out


def _said(record: Rec, facts: int = 0) -> str:
    title, what = text(record, "title"), text(record, "what")
    if what == "move":
        return f"{title} is moved."
    if what in ("add", "add_library"):
        return f"{title} is added to the Overview ({facts} facts); it is being written."
    return f"{title} is {'hidden' if what == 'hide' else 'shown'}."


def _no_facts(title: str, what: str) -> ToolError:
    return ToolError(f"no fact on this bid fits {title}, so nothing was added; {what}")


async def _add_widget(ctx: Ctx, description: str) -> tuple[Rec, int]:
    if ctx.widgets is None:
        raise ToolError(NOT_HERE)
    facts = ctx.ledger.state().facts
    model = InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        got = await define(model, description, facts)
    except ValueError as e:
        raise ToolError(f"the description could not be turned into a card: {e}") from e
    picked = len(w.select(w.scope_of(got.get("scope")), facts))
    if not picked:
        raise _no_facts(f"'{text(got, 'title')}'", "describe what it should show in other words, or say which facts it should take in")
    bid = ctx.ledger.bid
    record = arrange_ops.add_widget(bid, w.definition(got, shape=text(got, "shape", "writeup"), made=f"Added by the chat on {bid.bid_id}"))
    ctx.widgets.write(ctx.ledger, text(record, "widget_id"))
    return record, picked


async def _add_from_library(ctx: Ctx, widget_id: str) -> tuple[Rec, int]:
    if ctx.widgets is None:
        raise ToolError(NOT_HERE)
    found = next((d for d in w.read_library(ctx.ledger.bid.layout) if text(d, "id") == widget_id), None)
    if found is None:
        raise NotFound(f"no library widget {widget_id}; use an ID get_overview gives under library")
    picked = len(w.select(w.scope_of(found.get("scope")), ctx.ledger.state().facts))
    if not picked:
        raise _no_facts(f"'{text(found, 'title')}'", "it is not added")
    record = arrange_ops.add_from_library(ctx.ledger.bid, widget_id)
    ctx.widgets.write(ctx.ledger, widget_id)
    return record, picked


async def _change(ctx: Ctx, a: ChangeOverviewArgs) -> tuple[Rec, int]:
    """The layout change of the action, as its record and the facts a new card shows."""
    bid, card = ctx.ledger.bid, a.card or ""
    if a.action == "add_widget":
        return await _add_widget(ctx, a.description or "")
    if a.action == "add_from_library":
        return await _add_from_library(ctx, a.widget_id or "")
    if a.action == "move":
        return arrange_ops.move(bid, card, a.position or "", relative_to=a.relative_to or ""), 0
    return (arrange_ops.hide(bid, card) if a.action == "hide" else arrange_ops.show(bid, card)), 0


async def change_overview_tool(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    try:
        record, facts = await _change(ctx, a)
    except (BadRequest, NotFound, Conflict) as e:
        raise ToolError(str(e)) from e
    ctx.ledger.change_overview(record, source="chat")
    out: Rec = {"ok": True, "changed": _said(record, facts), "note": UNDO_NOTE}
    if text(record, "widget_id") and a.action in ("add_widget", "add_from_library"):
        out["widget_id"] = text(record, "widget_id")
    return out
