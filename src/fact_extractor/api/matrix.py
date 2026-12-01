"""The compliance matrix of a bid: the blocks of the buyer's documents, the proposal's parts, the rows and where each is
answered, and the workbook for the buyer.

Drafting asks the model (BLOCKS, CROSSWALK, PLACE) and spends tokens; it runs only when the page asks. Everything else
reads the stored answers and the ledger, so it works with no key.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from fastapi.responses import Response

from ..bid.manifest import Bid
from ..ledger import BadRequest
from ..matrix import NONE, VOLUME, WHOLE, MatrixService, Place, Row, View, target_label
from ..matrix.export import workbook
from ..store import safe_name
from .deps import BidDep, LedgerDep, Svc
from .views import fact_documents
from .wire import (
    MatrixBlockView,
    MatrixDecisionIn,
    MatrixDocView,
    MatrixDraftIn,
    MatrixPartView,
    MatrixPlaceView,
    MatrixPlanView,
    MatrixRowView,
    MatrixView,
)

router = APIRouter()


def _service(svc: Svc) -> MatrixService:
    return MatrixService(svc.summaries.model, log=svc.summaries.log)


def _place(p: Place) -> MatrixPlaceView:
    return MatrixPlaceView(targets=[*p.targets], status=p.status, cite=p.cite, why=p.why)


def _row(r: Row) -> MatrixRowView:
    return MatrixRowView(key=r.key, block=r.block, doc_no=r.doc_no, ref=r.ref, text=r.text, source=r.extra.get("source", ""),
                         units=[*r.units], fact_ids=[*r.fact_ids], priority=r.priority, origin=r.origin, terms=[*r.terms],
                         page=r.page, place=_place(r.place), answer=r.answer, comment=r.comment)


def places_of(v: View) -> dict[str, str]:
    """Every place a row can be answered in, in words, in the outline's order."""
    parts = {p.key: p for p in v.parts}
    volumes = list(dict.fromkeys(p.volume for p in v.parts if p.volume))
    keys = [*parts, *(VOLUME + vol for vol in volumes), WHOLE, NONE]
    return {k: target_label(k, parts) for k in keys}


def _wire(bid: Bid, v: View) -> MatrixView:
    return MatrixView(
        docs=[MatrixDocView(no=d.no, label=d.label, status=d.status, error=d.error, problems=[*d.problems]) for d in v.docs],
        parts=[MatrixPartView.model_validate(p.to_json()) for p in v.parts],
        places=places_of(v),
        blocks=[MatrixBlockView(key=b.block.key, doc_no=b.block.doc_no, label=b.block.label, kind=b.block.kind,
                                start=b.block.start, units=len(b.block.units), problems=[*b.block.problems],
                                place=_place(b.place), rows=b.rows, yields=b.yields) for b in v.blocks],
        rows=[_row(r) for r in v.rows], outside=[_row(r) for r in v.outside], unplaced=[_row(r) for r in v.unplaced],
        excluded=[_row(r) for r in v.excluded], lost=[dict(x) for x in v.lost],
        plan=MatrixPlanView(blocks=[*v.plan.blocks], crosswalk=v.plan.crosswalk, places=v.plan.places, calls=v.plan.calls),
        problems=[*v.problems], costs=dict(v.costs), documents=fact_documents(bid))


@router.get("/api/bids/{bid}/matrix")
async def get_matrix(bid: BidDep, ledger: LedgerDep, svc: Svc) -> MatrixView:
    return _wire(bid, _service(svc).view(ledger))


@router.post("/api/bids/{bid}/matrix/draft")
async def draft_matrix(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: MatrixDraftIn | None = None) -> MatrixView:
    """Ask the model for what is missing: the blocks of each buyer document, where each block is answered, where each
    form row is answered. `fresh` asks every step again. Spends tokens; `plan.calls` in the view says how many calls."""
    await _service(svc).draft(ledger, fresh=bool(body and body.fresh))
    return _wire(bid, _service(svc).view(ledger))


def _check_targets(targets: list[str] | None, v: View) -> None:
    if targets is None:
        return
    known = places_of(v)
    bad = [t for t in targets if t not in known]
    if bad:
        raise BadRequest(f"no place {', '.join(bad)}; places: {', '.join(known)}")
    if NONE in targets and len(targets) > 1:
        raise BadRequest("a row answered nowhere in the proposal has no other place")


def _check_key(body: MatrixDecisionIn, v: View) -> None:
    blocks = {b.block.key for b in v.blocks}
    rows = {r.key for r in [*v.rows, *v.outside, *v.unplaced, *v.excluded]}
    if body.what == "block" and body.key not in blocks:
        raise BadRequest(f"no block {body.key}")
    if body.what in ("row", "exclude", "include", "same", "answer") and body.key not in rows:
        raise BadRequest(f"no row {body.key}")
    if body.what == "same" and (body.as_ not in rows or body.as_ == body.key):
        raise BadRequest("same: `as` must name another row")
    if body.what == "add" and body.block not in blocks:
        raise BadRequest("an added row belongs to a block")


def _label(body: MatrixDecisionIn, v: View) -> str:
    """A name for the Changes page: the block's label, or the row's reference and the start of its text."""
    for b in v.blocks:
        if b.block.key == body.key:
            return b.block.label
    for r in [*v.rows, *v.outside, *v.unplaced, *v.excluded]:
        if r.key == body.key:
            return f"{r.ref}: {r.text[:60]}"
    return (body.text or "")[:60]


@router.post("/api/bids/{bid}/matrix/decide")
async def decide(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: MatrixDecisionIn) -> MatrixView:
    """One team decision: place a block or a row, mark a row not a requirement (or a requirement again), merge a repeat,
    add a row, or answer a row. One change on the Changes page, undone there."""
    service = _service(svc)
    v = service.view(ledger)
    _check_targets(body.targets, v)
    if body.what == "add":
        body = body.model_copy(update={"key": f"{body.block}|team-{uuid.uuid4().hex[:8]}"})
    _check_key(body, v)
    fields = {k: val for k, val in body.model_dump(exclude_none=True).items() if k != "as_"}
    if body.as_ is not None:
        fields["as"] = body.as_
    fields["label"] = _label(body, v)
    ledger.decide_matrix(fields, source="ui")
    return _wire(bid, service.view(ledger))


@router.get("/api/bids/{bid}/matrix.xlsx")
async def matrix_xlsx(bid: BidDep, ledger: LedgerDep, svc: Svc) -> Response:
    """The workbook for the buyer: the rows the proposal answers, where, and the team's answers."""
    v = _service(svc).view(ledger)
    labels = {d.no: d.label for d in fact_documents(bid)}
    raw = workbook(v, labels, f"{bid.manifest().name}: compliance matrix")
    name = f"{safe_name(bid.bid_id)}_compliance_matrix.xlsx"
    return Response(raw, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
