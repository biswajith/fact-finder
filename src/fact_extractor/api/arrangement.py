"""The assistant's arrangement of a bid's Overview: what it laid out and why, the role it is read as, the standard Overview, the
suggestions the reader accepts or declines, and laying it out on request."""

from __future__ import annotations

from fastapi import APIRouter

from ..domain.records import recs, text
from ..ledger import BadRequest, Conflict, Ledger, NotFound
from ..summaries import arrange_ops, arrangement, profiles, suggestions
from ..summaries import layout as overview_layout
from ..summaries import widgets as w
from ..summaries.planner import plan_overview
from .deps import BidDep, Config, LedgerDep, Svc, being_read
from .wire_overview import (ArrangementRoleIn, ArrangementStandardIn, ArrangementView, SuggestionAnswerIn)

router = APIRouter()
PATH = "/api/bids/{bid}/overview"


def view_of(ledger: Ledger, svc: Svc) -> ArrangementView:
    """The sidecar as the page reads it; `{planned: false}` for a bid the assistant did not lay out."""
    plan = arrangement.read(ledger.bid)
    if plan is None:
        return ArrangementView(planned=False)
    return ArrangementView.model_validate({
        "planned": True, "planned_by": text(plan, "planned_by"), "planned_at": text(plan, "planned_at"), "role": text(plan, "role"),
        "roles": [*profiles.ROLES], "arranged_by_reader": plan.get("arranged_by_reader") is True, "standard": plan.get("standard") is True,
        "why": recs(plan, "why"), "left_off": plan.get("left_off", []), "suggestions": suggestions.suggestions(ledger),
        "locked": [*arrangement.locked(ledger.bid)]})


def _planned(ledger: Ledger) -> None:
    if arrangement.read(ledger.bid) is None:
        raise NotFound("the assistant did not lay out this Overview")


@router.get(PATH + "/arrangement")
async def get_arrangement(ledger: LedgerDep, svc: Svc) -> ArrangementView:
    return view_of(ledger, svc)


@router.put(PATH + "/arrangement/role")
async def put_role(ledger: LedgerDep, svc: Svc, body: ArrangementRoleIn) -> ArrangementView:
    """Read the Overview as another role (no model call). 409 once the reader arranged it by hand."""
    _planned(ledger)
    try:
        arrangement.set_role(ledger.bid, body.role)
    except BadRequest as e:
        if "arranged by hand" in str(e):
            raise Conflict(str(e)) from e
        raise
    return view_of(ledger, svc)


@router.put(PATH + "/arrangement/standard")
async def put_standard(ledger: LedgerDep, svc: Svc, body: ArrangementStandardIn) -> ArrangementView:
    """Show the standard Overview (`standard`: true), or the assistant's layout again."""
    _planned(ledger)
    (arrangement.show_standard if body.standard else arrangement.back_to_planned)(ledger.bid)
    return view_of(ledger, svc)


@router.post(PATH + "/arrangement/suggestions/{suggestion_id}")
async def answer_suggestion(ledger: LedgerDep, svc: Svc, *, suggestion_id: str, body: SuggestionAnswerIn) -> ArrangementView:
    """Accept a suggestion (the card is shown, or added and queued to be written, and the ledger keeps an `overview` entry from the
    page; this does not lock the role) or decline it (it is not made again). 404 when it is not among the current suggestions."""
    _planned(ledger)
    found = next((s for s in suggestions.suggestions(ledger) if text(s, "id") == suggestion_id), None)
    if found is None:
        raise NotFound(f"no suggestion {suggestion_id}")
    bid = ledger.bid
    if not body.accept:
        arrangement.decline(bid, suggestion_id)
        return view_of(ledger, svc)
    if text(found, "kind") == "show":
        record = arrange_ops.show(bid, text(found, "key"), by_reader=False)
    else:
        title, prompt = suggestions.card_spec(bid, text(found, "key"))
        record = arrange_ops.add_card(bid, title, prompt, card_id=text(found, "key"), by_reader=False)
        svc.cards.queue(bid, [text(record, "card")], "accepted")
    ledger.change_overview(record, source="ui")
    return view_of(ledger, svc)


@router.post(PATH + "/arrange")
async def arrange(bid: BidDep, ledger: LedgerDep, svc: Svc, *, settings: Config) -> ArrangementView:
    """Lay the Overview out now, as the first read does (no model call): the eight cards in the role's order, then the cards with no
    answer are queued. A bid the assistant already laid out is returned as it is. 409 for a bid being read, with no facts, or whose
    Overview the reader arranged; 400 when no model key is set."""
    if arrangement.read(bid) is not None:
        return view_of(ledger, svc)
    if being_read(svc, bid):
        raise Conflict(f"{bid.manifest().name} is still being read")
    if not bid.paths.facts.is_file():
        raise Conflict("the bid has not been read yet")
    if overview_layout.read(bid.paths, w.card_ids(bid))["saved"] is True:
        raise Conflict("the Overview was arranged by hand: reset it first, or ask the assistant to change it")
    svc.models.reader(settings.model)  # refused here, with a message, when no model is available
    plan_overview(bid)
    svc.cards.queue_after_read(bid)
    return view_of(ledger, svc)
