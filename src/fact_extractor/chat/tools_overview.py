"""The Overview's cards in the chat: read each card (its state, why it is stale, a clipped answer and the facts it cites), and hide,
show, move or add one: a card from a title and a prompt, the Response outline card (a mirror of the bid's latest outline), or an older
widget. Each change is made by `summaries/arrange_ops.py`, as the page's are, and is kept as an `overview` entry of the ledger, so it
is a row on the Changes page with Undo. Changing the layout asks nothing of the plan (it is cheap and undone in one click). An added
card is queued to be written in the background by the card runner, for the reason `asked`; so is a card the customer asks to have
written again (`rewrite_card`: no ledger entry, nothing to undo). Adding a widget from a description asks the model once (DEFINE)."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.records import Rec, items, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Conflict, NotFound
from ..matrix import MatrixService
from ..outline import fingerprint, gather, latest_outline
from ..summaries import arrange_ops, arrangement, card_results
from ..summaries import layout as L
from ..summaries import widgets as w
from ..summaries.card_defs import OUTLINE_ID, CardDef
from ..summaries.card_results import CardResult
from ..summaries.define import define
from .args import ChangeOverviewArgs, GetOverviewArgs
from .card_state import DONE, NOT_WRITTEN, STALE, document_marks, facts_by_id, freshness
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog

UNDO_NOTE = "It is a change on the Changes page, where the customer can undo it."
NOT_HERE = "Adding a card is not available here: the Overview's widgets are not connected to this chat."


ANSWER_CLIP = 600  # characters of a card's answer get_overview shows
NO_WRITER = "Writing a card is not available here: the Overview's card writer is not connected to this chat."


@dataclass(frozen=True)
class _Now:
    """The bid as get_overview reads each card against it."""

    results: dict[str, CardResult]
    facts: dict[str, Rec]
    docs: list[str]
    defs: dict[str, CardDef]
    widgets: dict[str, Rec]


def _clipped(answer: str) -> str:
    return answer if len(answer) <= ANSWER_CLIP else answer[:ANSWER_CLIP].rstrip() + " ... (clipped)"


def _outline_state(ctx: Ctx) -> Rec:
    """The outline card's state, as the page draws it: no outline yet, made from the bid as it is, or made from an older bid."""
    bid = ctx.ledger.bid
    found = latest_outline(bid.paths)
    if found is None:
        return {"state": NOT_WRITTEN, "why_stale": [], "outline_id": ""}
    view = MatrixService(ctx.holder.model).view(ctx.ledger)
    stale = fingerprint(gather(bid, ctx.ledger, view), view) != text(found, "built_from")
    return {"state": STALE if stale else DONE, "why_stale": ["the bid changed since the outline was made"] if stale else [],
            "outline_id": text(found, "id")}


def _written(ctx: Ctx, card: CardDef, now: _Now) -> Rec:
    """What get_overview says of a card's answer: its state (a card queued or running first), why it is stale, a clipped answer, and
    the facts it cites."""
    bid = ctx.ledger.bid
    if not card.runs:
        return {**_outline_state(ctx), "answer": "", "cited": []}
    waiting = ctx.cards.status(bid, card.id) if ctx.cards is not None else None
    result = now.results.get(card.id)
    fresh = freshness(card, result, facts=now.facts, documents=now.docs)
    out: Rec = {"state": waiting[0] if waiting else fresh.state, "why_stale": [*fresh.why] if fresh.state == STALE else [],
                "answer": _clipped(result.answer) if result else "", "cited": [*result.cited] if result else []}
    if waiting:
        out["queued_for"] = waiting[1]
    if result and result.error:
        out["error"] = result.error
    return out


def _card_row(ctx: Ctx, card: str, now: _Now) -> Rec:
    if card in now.defs:
        return {"id": card, "title": now.defs[card].title, "kind": now.defs[card].kind, **_written(ctx, now.defs[card], now)}
    return {"id": card, "title": text(now.widgets.get(card, {}), "title", card), "kind": "widget"}  # an older widget, until those go


async def get_overview_tool(ctx: Ctx, a: GetOverviewArgs) -> Rec:
    bid = ctx.ledger.bid
    widgets = {text(d, "id"): d for d in w.on_bid(bid)}
    defs = {c.id: c for c in card_results.cards_of(bid)}
    now = _Now(card_results.read_all(bid), facts_by_id(ctx.ledger), document_marks(bid), defs, widgets)
    layout = L.read(bid.paths, w.card_ids(bid))
    columns = [strs({"c": c}, "c") for c in items(layout, "columns")]
    always = arrangement.locked(bid)
    cards: list[Json] = []
    for col, keys in enumerate(columns):
        for at, key in enumerate(keys):
            cards.append({**_card_row(ctx, key, now), "shown": True, "column": "right" if col else "left",
                          "position": at + 1, "always_shown": key in always})
    cards += [{**_card_row(ctx, k, now), "shown": False, "always_shown": k in always} for k in strs(layout, "hidden")]
    out: Rec = {"cards": cards}
    if not card_results.outline_on(bid):
        out["not_on_the_overview"] = [{"id": OUTLINE_ID, "title": defs[OUTLINE_ID].title, "add_with": "add_outline"}]
    if always:
        titles = ", ".join(defs[k].title if k in defs else k for k in always)
        out["note"] = f"The assistant laid this Overview out: {titles} are always shown and cannot be hidden."
    library: list[Json] = [{"widget_id": text(d, "id"), "title": text(d, "title"), "on_overview": text(d, "id") in widgets,
                            "facts": len(w.select(w.scope_of(d.get("scope")), ctx.ledger.state().facts))} for d in w.read_library(bid.layout)]
    return {**out, "library": library}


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
    model = InTurnLog(ctx.holder.model, ctx.tlog) if ctx.tlog else ctx.holder.model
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


def _queue(ctx: Ctx, card_id: str) -> None:
    """Queue the card to be written for the customer's asking (`asked`); it is never queued without the runner."""
    assert ctx.cards is not None
    ctx.cards.queue(ctx.ledger.bid, [card_id], "asked")


async def _add_card(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    record = arrange_ops.add_card(ctx.ledger.bid, a.title or "", a.prompt or "", kind="chat", by_reader=True)
    _queue(ctx, text(record, "card"))
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": f"{text(record, 'title')} is added to the Overview; it is being written.", "card_id": text(record, "card"),
            "note": UNDO_NOTE + " The answer arrives in the background; get_overview shows where it stands."}


async def _rewrite_card(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    bid, card = ctx.ledger.bid, card_results.card_of(ctx.ledger.bid, a.card or "")
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    if card is None:
        raise NotFound(f"no card {a.card}; use an id get_overview gives")
    if not card.runs:
        raise ToolError(f"{card.title} is drawn from the bid's latest outline and is never written; to bring it up to date make the "
                        "outline again with the outline tool, when the customer asks")
    if ctx.cards.status(bid, card.id) is not None:
        raise ToolError(f"{card.title} is already waiting to be written or being written, so nothing was changed; get_overview shows where it stands")
    _queue(ctx, card.id)
    return {"ok": True, "changed": f"{card.title} is being written again.",
            "note": "It is written in the background and replaces the earlier answer; this is not a change the customer can undo."}


async def _add_outline(ctx: Ctx) -> Rec:
    if latest_outline(ctx.ledger.bid.paths) is None:
        raise ToolError("the bid has no outline yet, so there is nothing for the card to show: make one first with the outline tool "
                        "(when the customer asks for it), then add the card")
    record = arrange_ops.add_outline(ctx.ledger.bid)
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": f"{text(record, 'title')} is added to the Overview; it shows the bid's latest outline.", "card_id": OUTLINE_ID,
            "note": UNDO_NOTE}


async def _changed_layout(ctx: Ctx, a: ChangeOverviewArgs) -> tuple[Rec, int]:
    """The layout change of the action, as its record and the facts a new widget shows."""
    bid, card = ctx.ledger.bid, a.card or ""
    if a.action == "add_widget":
        return await _add_widget(ctx, a.description or "")
    if a.action == "add_from_library":
        return await _add_from_library(ctx, a.widget_id or "")
    if a.action == "move":
        return arrange_ops.move(bid, card, a.position or "", relative_to=a.relative_to or ""), 0
    return (arrange_ops.hide(bid, card) if a.action == "hide" else arrange_ops.show(bid, card)), 0


async def _layout(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    """A change of the layout (hide, show, move, add a widget), kept as an entry of the ledger."""
    record, facts = await _changed_layout(ctx, a)
    ctx.ledger.change_overview(record, source="chat")
    out: Rec = {"ok": True, "changed": _said(record, facts), "note": UNDO_NOTE}
    if text(record, "widget_id") and a.action in ("add_widget", "add_from_library"):
        out["widget_id"] = text(record, "widget_id")
    return out


async def change_overview_tool(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    try:
        if a.action == "add_card":
            return await _add_card(ctx, a)
        if a.action == "rewrite_card":
            return await _rewrite_card(ctx, a)
        if a.action == "add_outline":
            return await _add_outline(ctx)
        return await _layout(ctx, a)
    except (BadRequest, NotFound, Conflict) as e:
        raise ToolError(str(e)) from e
