"""The Overview's cards in the chat: read each card (its state, why it is stale, a clipped answer and the facts it cites), and hide,
show, move or add one: a card from a title and a prompt, or the Response outline card (a mirror of the bid's latest outline). Each change is made by `summaries/arrange_ops.py`, as the page's are, and is kept as an `overview` entry of the ledger, so it
is a row on the Changes page with Undo. Changing the layout asks nothing of the plan (it is cheap and undone in one click). An added
card is queued to be written in the background by the card runner, for the reason `asked`; so is a card the customer asks to have
written again (`rewrite_card`: no ledger entry, nothing to undo). `add_point` adds a point to a card's prompt as it is at the call; `edit_card` and `reset_card` change the prompt a card is written
from (a system card runs on the bid's own wording until it is reset) and queue it again; both are ledger entries, undone by putting
the earlier wording back. `add_card`, `add_point` and `edit_card` need `get_overview` called earlier in the same turn
(`Ctx.overview_read`)."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.records import Rec, items, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Conflict, NotFound
from ..matrix import MatrixService
from ..outline import changed_since, latest_outline
from ..summaries import arrange_ops, arrangement, card_results
from ..summaries import layout as L
from ..summaries import widgets as w
from ..summaries.card_defs import OUTLINE_ID, CardDef
from ..summaries.card_results import CardResult
from .args import ChangeOverviewArgs, GetOverviewArgs
from .card_state import DONE, NOT_WRITTEN, STALE, document_marks, facts_by_id, freshness
from .ctx import Ctx
from .errors import ToolError

UNDO_NOTE = "It is a change on the Changes page, where the customer can undo it."


ANSWER_CLIP = 600  # characters of a card's answer get_overview shows
NO_WRITER = "Writing a card is not available here: the Overview's card writer is not connected to this chat."


@dataclass(frozen=True)
class _Now:
    """The bid as get_overview reads each card against it."""

    results: dict[str, CardResult]
    facts: dict[str, Rec]
    docs: list[str]
    defs: dict[str, CardDef]


def _clipped(answer: str) -> str:
    return answer if len(answer) <= ANSWER_CLIP else answer[:ANSWER_CLIP].rstrip() + " ... (clipped)"


def _outline_state(ctx: Ctx) -> Rec:
    """The outline card's state, as the page draws it: no outline yet, made from the bid as it is, or made from an older bid."""
    bid = ctx.ledger.bid
    found = latest_outline(bid.paths)
    if found is None:
        return {"state": NOT_WRITTEN, "why_stale": [], "outline_id": ""}
    view = MatrixService(ctx.holder.model).view(ctx.ledger)
    stale = changed_since(ctx.ledger, view, found)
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
        found = now.defs[card]
        prompt = {"prompt": found.prompt} if found.runs else {}  # the wording it is written from for this bid (`cards_of` applies an edit)
        return {"id": card, "title": found.title, "kind": found.kind, **prompt, **_written(ctx, found, now)}
    return {"id": card, "title": card, "kind": "widget"}  # an older widget no card stands for


async def get_overview_tool(ctx: Ctx, a: GetOverviewArgs) -> Rec:
    bid = ctx.ledger.bid
    defs = {c.id: c for c in card_results.cards_of(bid)}
    now = _Now(card_results.read_all(bid), facts_by_id(ctx.ledger), document_marks(bid), defs)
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
    ctx.overview_read = {text(c, "id"): text(c, "prompt") for c in cards if isinstance(c, dict) and "prompt" in c}
    if not card_results.outline_on(bid):
        out["not_on_the_overview"] = [{"id": OUTLINE_ID, "title": defs[OUTLINE_ID].title, "add_with": "add_outline"}]
    if always:
        titles = ", ".join(defs[k].title if k in defs else k for k in always)
        out["note"] = f"The assistant laid this Overview out: {titles} are always shown and cannot be hidden."
    return out


def _said(record: Rec) -> str:
    title, what = text(record, "title"), text(record, "what")
    if what == "move":
        return f"{title} is moved."
    return f"{title} is {'hidden' if what == 'hide' else 'shown'}."


def _queue(ctx: Ctx, card_id: str) -> None:
    """Queue the card to be written for the customer's asking (`asked`); it is never queued without the runner."""
    assert ctx.cards is not None
    ctx.cards.queue(ctx.ledger.bid, [card_id], "asked")


def _read_first(ctx: Ctx) -> None:
    """add_card and add_point rest on this turn's reading of the Overview (chat history keeps no tool results)."""
    if ctx.overview_read is None:
        raise ToolError("Read the Overview with get_overview first in this turn: a card already on it may cover this topic (add_point).")


async def _add_card(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    _read_first(ctx)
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


def _unchanged_since_read(ctx: Ctx, card: str) -> None:
    """edit_card sends a whole prompt, written from this turn's get_overview: it is refused when the card's wording is not the one read."""
    if ctx.overview_read is None:
        raise ToolError("Read the Overview with get_overview first in this turn: edit_card sends the card's whole prompt, "
                        "and it must be the wording get_overview gives now.")
    found = card_results.card_of(ctx.ledger.bid, card)
    if found is None or not found.runs:
        return  # the change itself says there is no such card, or that the outline card has no prompt
    if card not in ctx.overview_read:
        raise ToolError(f"{found.title} was not in this turn's get_overview: read it again before editing it")
    if found.prompt != ctx.overview_read[card]:
        raise ToolError(f"{found.title}'s prompt changed after get_overview read it. Its prompt now is: {found.prompt!r}. "
                        "Send the whole prompt with your change made to this wording (or add_point for one more point).")


async def _add_point(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    _read_first(ctx)
    card, point = a.card or "", " ".join((a.point or "").split())
    record = arrange_ops.add_point(ctx.ledger.bid, card, point)
    _queue(ctx, text(record, "card"))
    ctx.ledger.change_overview(record, source="chat")
    hidden = card in strs(L.read(ctx.ledger.bid.paths, w.card_ids(ctx.ledger.bid)), "hidden")
    note = UNDO_NOTE + " The answer arrives in the background; get_overview shows where it stands."
    if hidden:
        note += " The card is hidden: show puts it on the Overview."
    return {"ok": True, "changed": f"{text(record, 'title')} now also covers: {point.rstrip('.')}; it is being written again.", "note": note}


async def _edit_card(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    _unchanged_since_read(ctx, a.card or "")
    record = arrange_ops.edit_prompt(ctx.ledger.bid, a.card or "", a.prompt or "")
    _queue(ctx, text(record, "card"))
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": f"{text(record, 'title')} has the new prompt; it is being written again.",
            "note": UNDO_NOTE + " The answer arrives in the background; get_overview shows where it stands."}


async def _reset_card(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    if ctx.cards is None:
        raise ToolError(NO_WRITER)
    record = arrange_ops.reset_prompt(ctx.ledger.bid, a.card or "")
    _queue(ctx, text(record, "card"))
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": f"{text(record, 'title')} is back on its shipped prompt; it is being written again.",
            "note": UNDO_NOTE + " The answer arrives in the background; get_overview shows where it stands."}


async def _add_outline(ctx: Ctx) -> Rec:
    if latest_outline(ctx.ledger.bid.paths) is None:
        raise ToolError("the bid has no outline yet, so there is nothing for the card to show: make one first with the outline tool "
                        "(when the customer asks for it), then add the card")
    record = arrange_ops.add_outline(ctx.ledger.bid)
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": f"{text(record, 'title')} is added to the Overview; it shows the bid's latest outline.", "card_id": OUTLINE_ID,
            "note": UNDO_NOTE}


async def _layout(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    """A change of the layout (hide, show, move), kept as an entry of the ledger."""
    bid, card = ctx.ledger.bid, a.card or ""
    if a.action == "move":
        record = arrange_ops.move(bid, card, a.position or "", relative_to=a.relative_to or "")
    else:
        record = arrange_ops.hide(bid, card) if a.action == "hide" else arrange_ops.show(bid, card)
    ctx.ledger.change_overview(record, source="chat")
    return {"ok": True, "changed": _said(record), "note": UNDO_NOTE}


async def change_overview_tool(ctx: Ctx, a: ChangeOverviewArgs) -> Rec:
    try:
        if a.action == "add_card":
            return await _add_card(ctx, a)
        if a.action == "add_point":
            return await _add_point(ctx, a)
        if a.action == "rewrite_card":
            return await _rewrite_card(ctx, a)
        if a.action == "edit_card":
            return await _edit_card(ctx, a)
        if a.action == "reset_card":
            return await _reset_card(ctx, a)
        if a.action == "add_outline":
            return await _add_outline(ctx)
        return await _layout(ctx, a)
    except (BadRequest, NotFound, Conflict) as e:
        raise ToolError(str(e)) from e
