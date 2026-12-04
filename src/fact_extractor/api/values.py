"""The current value of every key: what each says, which facts state it, the other values stated, the conflict between
buyer sources if there is one; and setting a value."""

from __future__ import annotations

from fastapi import APIRouter

from ..domain.records import Rec, number, strs, text
from ..ledger import Ledger, NotFound, State
from .deps import BidDep, LedgerDep, Svc
from .wire import SourceView, ValueIn, ValuesView, ValueView

router = APIRouter()


def _source(state: State, fact_id: str) -> SourceView | None:
    f = state.get(fact_id)
    if f is None:
        return None
    return SourceView(fact_id=fact_id, text=text(f, "text"), doc_no=number(f, "doc_no"), doc_id=text(f, "doc_id"),
                      level=number(f, "level"))


def value_view(ledger: Ledger, state: State, v: Rec) -> ValueView:
    """A value with its sources (the facts that state it) and its key conflict (None when the buyer's sources agree)."""
    sources = [s for i in strs(v, "fact_ids") if (s := _source(state, i)) is not None]
    conflict = next((c for c in state.conflicts if c.get("origin") == "key" and text(c, "reason") == f"key {text(v, 'key')}"), None)
    return ValueView.model_validate({**v, "sources": [s.model_dump() for s in sources],
                                     "conflict": {**conflict, "voices": ledger.voices(conflict)} if conflict else None})


@router.get("/api/bids/{bid}/values")
async def list_values(bid: BidDep, ledger: LedgerDep) -> ValuesView:
    state = ledger.state()
    return ValuesView(values=[value_view(ledger, state, v) for v in state.values])


@router.put("/api/bids/{bid}/values/{key}")
async def set_value(bid: BidDep, ledger: LedgerDep, svc: Svc, *, key: str, body: ValueIn) -> ValueView:
    """Change the current value of a key: one change, which the Changes page can undo. The facts that state the key are not
    touched. `new` allows a key no fact carries yet."""
    got = ledger.set_value(key, body.value, body.kind, reason=body.reason, source="ui", new=body.new)
    svc.summaries.notify_change(ledger)
    if not got:
        raise NotFound(f"no value has the key {key}")
    return value_view(ledger, ledger.state(), got)
