"""The Overview's widgets (docs/overview-widgets-proposal.md): list them, make one from a description, correct the facts it
uses in words, pin a write-up, chart or table from the chat, keep one in the library, write one again, take one off the bid.

The built-in cards are the summary sections (`summaries.py`); these are the cards a reader adds."""

from __future__ import annotations

from fastapi import APIRouter

from ..chat.charts import stored_chart
from ..domain.records import Rec, recs, strs, sub, text
from ..ledger import BadRequest, NotFound
from ..summaries import widgets as w
from ..summaries.define import define, refine
from ..summaries.table import stored_table
from ..summaries.widget_service import scope_from_cited
from ..summaries.writeup import stored_writeup
from .deps import BidDep, LedgerDep, Svc
from .wire import (
    LibraryView,
    Ok,
    WidgetFields,
    WidgetIn,
    WidgetPinIn,
    WidgetPreview,
    WidgetPreviewIn,
    WidgetProposal,
    WidgetProposeIn,
    WidgetRefined,
    WidgetRefineIn,
    WidgetsView,
    WidgetTried,
    WidgetTryIn,
    WidgetView,
)

router = APIRouter()


def _checked_id(widget_id: str) -> str:
    if not w.WIDGET_ID.match(widget_id):
        raise NotFound(f"no widget {widget_id}")
    return widget_id


def _view(svc: Svc, ledger: LedgerDep, widget_id: str) -> WidgetView:
    return WidgetView.model_validate(svc.widgets.one(ledger, widget_id))


@router.get("/api/bids/{bid}/widgets")
async def list_widgets(ledger: LedgerDep, svc: Svc) -> WidgetsView:
    """The bid's widgets, its own and the library's it shows, each with what was written for it."""
    return WidgetsView.model_validate({"widgets": svc.widgets.view(ledger)})


@router.post("/api/bids/{bid}/widgets/propose")
async def propose(ledger: LedgerDep, svc: Svc, body: WidgetProposeIn) -> WidgetProposal:
    """What the reader asked to see, as a widget to check before it is made: one model call. Nothing is stored."""
    facts = ledger.state().facts
    got = await define(svc.widgets.model, body.description, facts)
    return WidgetProposal.model_validate({**got, "preview": w.preview(sub(got, "scope"), facts)})


@router.post("/api/bids/{bid}/widgets/refine")
async def refine_scope(ledger: LedgerDep, svc: Svc, body: WidgetRefineIn) -> WidgetRefined:
    """The facts a widget uses, corrected in the reader's words: one model call. Says which facts the correction dropped
    and added. Nothing is stored."""
    facts = ledger.state().facts
    before = w.scope_of(body.scope.model_dump())
    got = await refine(svc.widgets.model, about=body.about, scope=before, said=body.said, facts=facts,
                       form=body.model_dump(include={"shape", "columns"}))
    return WidgetRefined.model_validate({**got, "preview": w.preview(sub(got, "scope"), facts),
                                         "change": w.difference(before, sub(got, "scope"), facts)})


@router.post("/api/bids/{bid}/widgets/preview")
async def preview(ledger: LedgerDep, body: WidgetPreviewIn) -> WidgetPreview:
    """The facts a scope selects on this bid."""
    return WidgetPreview.model_validate(w.preview(w.scope_of(body.scope.model_dump()), ledger.state().facts))


@router.post("/api/bids/{bid}/widgets/try")
async def try_draft(ledger: LedgerDep, svc: Svc, body: WidgetTryIn) -> WidgetTried:
    """Write a draft once to see what it gives (a write-up is two model calls, a table one for each 60 facts), before it is
    added or saved. Only what was written is stored; a widget then made from the same words, shape and facts keeps it
    instead of being written again."""
    out = await svc.widgets.attempt(ledger, about=body.about, scope=body.scope.model_dump(),
                                    form=body.model_dump(include={"shape", "columns"}))
    return WidgetTried.model_validate(out)


@router.post("/api/bids/{bid}/widgets")
async def create(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: WidgetIn) -> WidgetView:
    """A new widget, this bid's own or in the library (and shown here). It is written in the background."""
    fields: Rec = body.model_dump(exclude={"library", "tried"})
    if body.library:
        d = w.add_to_library(bid, w.definition(fields, shape=body.shape, made=f"Added from a description on {bid.bid_id}; in the library"))
    else:
        d = w.add_own(bid, w.definition(fields, shape=body.shape, made=f"Added from a description on {bid.bid_id}"))
    if not svc.widgets.adopt(ledger, text(d, "id"), body.tried):
        svc.widgets.write(ledger, text(d, "id"))
    return _view(svc, ledger, text(d, "id"))


@router.post("/api/bids/{bid}/widgets/pin")
async def pin(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: WidgetPinIn) -> WidgetView:
    """A write-up, chart or table the chat stored, as a widget of this bid. It keeps what the chat wrote; nothing is written.
    A table's scope is every fact it was given, so the facts in no row stay known when it is written again."""
    if sum(map(bool, (body.writeup_id, body.chart_id, body.table_id))) != 1:
        raise BadRequest("name one write-up, chart or table to pin")
    if body.writeup_id:
        found = stored_writeup(bid.paths, body.writeup_id)
        if found is None:
            raise NotFound(f"no summary {body.writeup_id}")
        cited = [i for s in recs(found, "sections") for i in strs(s, "fact_ids")]
        fields: Rec = {"title": text(found, "title"), "about": text(found, "about") or text(found, "title"), "scope": scope_from_cited(cited)}
        return WidgetView.model_validate(svc.widgets.pin(ledger, fields=fields, shape="writeup", made="Pinned from the chat",
                                                         kept={"writeup_id": body.writeup_id, "chart_id": "", "table_id": ""}))
    if body.table_id:
        table = stored_table(bid.paths, body.table_id)
        if table is None:
            raise NotFound(f"no table {body.table_id}")
        given = [i for r in recs(table, "rows") for i in strs(r, "fact_ids")] + [text(f, "fact_id") for f in recs(table, "uncovered")]
        fields = {"title": text(table, "title")[:w.MAX_TITLE], "about": (text(table, "about") or text(table, "title"))[:w.MAX_ABOUT], "columns": table.get("columns"), "scope": scope_from_cited(given)}
        return WidgetView.model_validate(svc.widgets.pin(ledger, fields=fields, shape="table", made="Pinned from the chat",
                                                         kept={"writeup_id": "", "chart_id": "", "table_id": body.table_id}))
    chart = stored_chart(bid.paths, body.chart_id)
    if chart is None:
        raise NotFound(f"no chart {body.chart_id}")
    cited = [i for p in [*recs(chart, "points"), *recs(chart, "tasks")] for i in strs(p, "fact_ids")]
    fields = {"title": text(chart, "title"), "about": f"A chart: {text(chart, 'title')}", "scope": scope_from_cited(cited)}
    return WidgetView.model_validate(svc.widgets.pin(ledger, fields=fields, shape="chart", made="Pinned from the chat",
                                                     kept={"writeup_id": "", "chart_id": body.chart_id, "table_id": ""}))


@router.put("/api/bids/{bid}/widgets/{widget_id}")
async def edit(bid: BidDep, ledger: LedgerDep, svc: Svc, *, widget_id: str, body: WidgetFields) -> WidgetView:
    """Change a widget's title, what it shows or the facts it uses. A library widget changes on every bid that shows it. A
    trial write-up of the change (`tried`) is kept here instead of writing it again."""
    d = w.update(bid, _checked_id(widget_id), body.model_dump(exclude={"tried"}))
    if text(d, "shape") in w.WRITTEN and not svc.widgets.adopt(ledger, widget_id, body.tried) and text(d, "refresh") == "on_open":
        svc.widgets.write(ledger, widget_id)
    return _view(svc, ledger, widget_id)


@router.post("/api/bids/{bid}/widgets/{widget_id}/write")
async def write(ledger: LedgerDep, svc: Svc, widget_id: str) -> WidgetView:
    """Write a widget again, now, from its facts as they are."""
    svc.widgets.write(ledger, _checked_id(widget_id))
    return _view(svc, ledger, widget_id)


@router.post("/api/bids/{bid}/widgets/{widget_id}/library")
async def to_library(bid: BidDep, ledger: LedgerDep, svc: Svc, *, widget_id: str) -> WidgetView:
    """Keep one of this bid's widgets in the library, for every bid. A widget pinned from the chat names this bid's facts,
    so its facts are first chosen by kind from what it shows (one model call)."""
    d = w.find(bid, _checked_id(widget_id))
    scope = sub(d, "scope")
    if not w.portable(scope):
        scope = sub(await define(svc.widgets.model, text(d, "about"), ledger.state().facts), "scope")
    w.move_to_library(bid, widget_id, scope)
    svc.widgets.write(ledger, widget_id)
    return _view(svc, ledger, widget_id)


@router.delete("/api/bids/{bid}/widgets/{widget_id}")
async def remove(bid: BidDep, widget_id: str) -> Ok:
    """Take a widget off this bid. A library widget stays in the library."""
    w.remove(bid, _checked_id(widget_id))
    return Ok()


@router.get("/api/bids/{bid}/widgets/library")
async def library(bid: BidDep, ledger: LedgerDep) -> LibraryView:
    """The library, each widget with the facts it would use on this bid."""
    facts, shown = ledger.state().facts, set(w.card_ids(bid))
    return LibraryView.model_validate({"widgets": [
        {**{k: d.get(k) for k in ("id", "title", "about", "shape", "columns", "refresh", "made", "version")}, "shown": text(d, "id") in shown,
         "preview": w.preview(sub(d, "scope"), facts)} for d in w.read_library(bid.layout)]})


@router.post("/api/bids/{bid}/widgets/library/{widget_id}")
async def add_from_library(bid: BidDep, ledger: LedgerDep, svc: Svc, *, widget_id: str) -> WidgetView:
    """Show a library widget on this bid; it is written from this bid's facts."""
    w.show_from_library(bid, _checked_id(widget_id))
    svc.widgets.write(ledger, widget_id)
    return _view(svc, ledger, widget_id)


@router.delete("/api/widgets/library/{widget_id}")
async def delete_from_library(svc: Svc, widget_id: str) -> Ok:
    """Delete a library widget: every bid that showed it drops it."""
    w.delete_from_library(svc.layout, _checked_id(widget_id))
    return Ok()
