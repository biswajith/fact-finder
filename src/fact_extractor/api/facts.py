"""The facts of a bid: the list (filters, views, paging), one fact, the CSV, and adding, editing, deleting and restoring."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import Field

from ..chat import check_fact
from ..domain.records import Rec, number, recs
from ..ledger import BadRequest, NotFound, listing
from ..store import safe_name
from .deps import BidDep, LedgerDep, Svc
from .views import fact_documents, fact_view, fact_views
from .wire import CheckedFactView, FactIn, FactList, FactPatch, FactView, ItemView, Ok, ReasonIn, Wire

router = APIRouter()


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _ints(value: str, what: str) -> tuple[int, ...]:
    try:
        return tuple(int(v) for v in _csv(value))
    except ValueError:
        raise BadRequest(f"{what} must be whole numbers separated by commas") from None


class FilterQuery(Wire):
    """The query every fact list takes. List values are comma-separated; an empty value does not filter."""

    q: str = ""
    categories: str = ""
    statuses: str = ""
    flags: str = ""
    page_from: int | None = None
    page_to: int | None = None
    view: Literal["All", "Bid", "After award"] = "All"
    split_only: bool = False
    edited: bool = False
    include_deleted: bool = False
    docs: str = ""
    levels: str = ""

    def filters(self) -> listing.Filters:
        pages = (self.page_from or 1, self.page_to or 10**9) if self.page_from or self.page_to else None
        return listing.Filters(
            self.q, tuple(_csv(self.categories)), tuple(_csv(self.statuses)), tuple(_csv(self.flags)), pages, self.view,
            self.split_only, self.edited, self.include_deleted, _ints(self.docs, "docs"), _ints(self.levels, "levels"))


class ListQuery(FilterQuery):
    offset: int = Field(0, ge=0)
    limit: int = Field(60, ge=1, le=100000)


class CsvQuery(FilterQuery):
    audience: Literal["team", "external"] = "team"


@router.get("/api/bids/{bid}/facts")
async def list_facts(bid: BidDep, ledger: LedgerDep, q: Annotated[ListQuery, Query()]) -> FactList:
    """The facts that pass the filters, as items (a point stated in several places is one item), `limit` items from `offset`.
    `by_category` counts the facts that pass every filter but the category."""
    state, f = ledger.state(), q.filters()
    rows = listing.filtered(state.facts, f)
    by_category = Counter(str(r["category"]) for r in listing.filtered(state.facts, f, with_categories=False))
    page = listing.make_items(rows)[q.offset:q.offset + q.limit]
    report = ledger.report() or {}
    pages = number(report, "pages") or max((number(c, "page") for r in state.facts for c in recs(r, "citations")), default=1)
    return FactList(
        total=len(rows), offset=q.offset, limit=q.limit, by_category=dict(by_category), documents=fact_documents(bid), pages=pages,
        items=[ItemView(kind=it.kind, title=it.title, facts=fact_views(it.facts)) for it in page])


@router.get("/api/bids/{bid}/facts.csv")
async def facts_csv(bid: BidDep, ledger: LedgerDep, q: Annotated[CsvQuery, Query()]) -> Response:
    """The CSV of the filtered list. `audience=external` leaves out the citations of internal documents, and the facts that
    cite only those."""
    rows = listing.filtered(ledger.state().facts, q.filters())
    name = f"{safe_name(bid.bid_id)}_bid_facts"
    if q.audience == "external":
        rows, name = listing.external_view(rows), f"{name}_external"
    return Response(listing.to_csv(rows), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/api/bids/{bid}/facts/{fact_id}")
async def get_fact(bid: BidDep, ledger: LedgerDep, fact_id: str) -> FactView:
    found = ledger.state().get(fact_id)
    if found is None:
        raise NotFound(f"no fact {fact_id}")
    return fact_view(found)


def _with_check(fact: Rec, check: Rec) -> CheckedFactView:
    return CheckedFactView.model_validate({**listing.with_computed(fact), **({"check": check} if check else {})})


@router.post("/api/bids/{bid}/facts")
async def add_fact(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: FactIn) -> CheckedFactView:
    f = ledger.add(body.model_dump(exclude_none=True), source="ui")
    check = await check_fact(ledger, svc.checker, f, source="ui")
    svc.summaries.notify_change(ledger)
    return _with_check(f, check)


@router.patch("/api/bids/{bid}/facts/{fact_id}")
async def patch_fact(bid: BidDep, ledger: LedgerDep, svc: Svc, *, fact_id: str, body: FactPatch) -> CheckedFactView:
    fields: Rec = body.model_dump(exclude_unset=True)
    reason = str(fields.pop("reason", None) or "")
    f = ledger.edit_fact(fact_id, fields, reason, source="ui")
    check = await check_fact(ledger, svc.checker, f, source="ui", kind="edited") if "text" in fields else {}
    svc.summaries.notify_change(ledger)
    return _with_check(f, check)


@router.delete("/api/bids/{bid}/facts/{fact_id}")
async def delete_fact(bid: BidDep, ledger: LedgerDep, svc: Svc, *, fact_id: str, body: ReasonIn | None = None) -> Ok:
    ledger.delete(fact_id, (body.reason if body else None) or "", source="ui")
    svc.summaries.notify_change(ledger)
    return Ok()


@router.post("/api/bids/{bid}/facts/{fact_id}/restore")
async def restore_fact(bid: BidDep, ledger: LedgerDep, svc: Svc, *, fact_id: str) -> FactView:
    f = ledger.restore(fact_id, source="ui")
    svc.summaries.notify_change(ledger)
    return fact_view(f)
