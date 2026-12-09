"""The compliance matrix of a bid: the blocks of the buyer's documents, the proposal's parts, the rows and where each is
answered, and the workbook for the buyer.

Drafting asks the model (BLOCKS, CROSSWALK, PLACE) and spends tokens; it runs only when the page asks. Everything else
reads the stored answers and the ledger, so it works with no key.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import Response

from ..bid.manifest import Bid
from ..ledger import Conflict
from ..matrix import MatrixService, Place, Row, View
from ..matrix.decide import decide as decide_matrix
from ..matrix.model import place_list
from ..matrix.export import workbook
from ..store import safe_name
from .deps import BidDep, LedgerDep, Svc, being_read
from .views import fact_documents
from .wire import (
    MatrixBlockView,
    MatrixDecisionIn,
    MatrixDocView,
    MatrixDraftIn,
    MatrixPartView,
    MatrixPlaceView,
    MatrixRowView,
    MatrixView,
)

router = APIRouter()


def _service(svc: Svc) -> MatrixService:
    return MatrixService(svc.holder.model)


def _place(p: Place) -> MatrixPlaceView:
    return MatrixPlaceView(targets=[*p.targets], status=p.status, cite=p.cite)


def _row(r: Row) -> MatrixRowView:
    return MatrixRowView(key=r.key, block=r.block, doc_no=r.doc_no, ref=r.ref, text=r.text, source=r.source,
                         units=[*r.units], priority=r.priority, origin=r.origin, terms=[*r.terms],
                         page=r.page, place=_place(r.place), answer=r.answer, comment=r.comment)


def places_of(v: View) -> dict[str, str]:
    """Every place a row can be answered in, in words, in the outline's order."""
    return {target: words for _, target, words in place_list(v.parts)}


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
        calls=v.calls, redo_calls=v.redo_calls, problems=[*v.problems], documents=fact_documents(bid))


@router.get("/api/bids/{bid}/matrix")
async def get_matrix(bid: BidDep, ledger: LedgerDep, svc: Svc) -> MatrixView:
    return _wire(bid, _service(svc).view(ledger))


@router.post("/api/bids/{bid}/matrix/draft")
async def draft_matrix(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: MatrixDraftIn | None = None) -> MatrixView:
    """Ask the model for what is missing: the blocks of each buyer document, where each block is answered, where each
    form row is answered. `fresh` asks every step again. Spends tokens; `calls` and `redo_calls` in the view say at most
    how many. 409 while the bid is being read: the reading asks BLOCKS for its buyer documents itself."""
    if being_read(svc, bid):
        raise Conflict(f"{bid.manifest().name} is still being read")
    await _service(svc).draft(ledger, fresh=bool(body and body.fresh))
    return _wire(bid, _service(svc).view(ledger))


@router.post("/api/bids/{bid}/matrix/decide")
async def decide(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: MatrixDecisionIn) -> MatrixView:
    """One team decision: place a block or a row, mark a row not a requirement (or a requirement again), or answer a
    row. One change on the Changes page, undone there."""
    service = _service(svc)
    return _wire(bid, decide_matrix(service, ledger, [body.model_dump(exclude_none=True)], source="ui"))


@router.get("/api/bids/{bid}/matrix.xlsx")
async def matrix_xlsx(bid: BidDep, ledger: LedgerDep, svc: Svc) -> Response:
    """The workbook for the buyer: the rows the proposal answers, where, and the team's answers."""
    v = _service(svc).view(ledger)
    labels = {d.no: d.label for d in fact_documents(bid)}
    raw = workbook(v, labels, f"{bid.manifest().name}: compliance matrix")
    name = f"{safe_name(bid.bid_id)}_compliance_matrix.xlsx"
    return Response(raw, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
