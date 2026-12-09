"""The changes feed: everything the team and the chat changed on top of the built bid, and what each document changed,
already worded; and undo of the edits."""

from __future__ import annotations

from fastapi import APIRouter

from ..bid.manifest import Bid, stamp
from ..chat.bidrecord import DueSides, due_sides
from ..domain.records import Rec
from ..ledger import BadRequest, Ledger
from ..summaries import arrange_ops
from .deps import BidDep, LedgerDep, Svc
from .wire import ChangeView, Ok

router = APIRouter()

DOC_PREFIX = "doc:"
DUE_ID = "due:"
_SHOWN = ("values", "replaced", "removed", "kept", "stale", "added", "settled", "raised", "corrections")


def document_rows(ledger: Ledger) -> list[Rec]:
    """One row for each document that has something to show (a team correction it was weighed against counts), worded like
    a ledger row but never undone as a whole."""
    return [{"id": f"{DOC_PREFIX}{e['doc_no']}", "op": "document", "source": "document", "at": e["at"], "fact_id": None,
             "undone": False, "fields": e} for e in ledger.document_changes() if any(e[k] for k in _SHOWN)]


def _day(iso: str) -> str:
    return iso[:10]


def due_rows(ledger: Ledger) -> list[Rec]:
    """The bid's due date when a typed date and a buyer document's compete: the newest wins (the owner's rule of 2026-12-09),
    and this row says which won and offers the other. It is derived like the document rows, never stored."""
    sides: DueSides | None = due_sides(ledger)
    if sides is None:
        return []
    typed, doc = sides["typed"], sides["document"]["value"]
    uploaded = f"{sides['label']} uploaded on {_day(sides['uploaded_at'])}"
    if sides["winner"] == "document":
        title = f"Due date: typed {typed} \u2192 document {doc} (uploaded {_day(sides['uploaded_at'])})"
        words = f"{uploaded}, after the date was typed on {_day(sides['typed_at'])}: its date applies."
        source, action = "document", "Keep the typed date"
    else:
        title = f"Due date: document {doc} (uploaded {_day(sides['uploaded_at'])}) \u2192 typed {typed}"
        words = f"The date was typed on {_day(sides['typed_at'])}, after {uploaded}: the typed date applies."
        source, action = "ui", "Use the document's date"
    return [{"id": DUE_ID, "op": "due", "at": max(sides["typed_at"], sides["uploaded_at"]), "fact_id": None, "undone": False,
             "description": words, "source": source, "fields": {"label": sides["label"], "title": title, "action": action}}]


def switch_due(bid: Bid, ledger: Ledger) -> None:
    """Take the other date: the typed date is stamped now (newest again), or stamped as of the document's upload (a tie goes to
    the document). Refused when the two no longer compete."""
    sides = due_sides(ledger)
    if sides is None:
        raise BadRequest("the due date is not decided between a typed date and a document's any more")
    with bid.lock:
        m = bid.manifest()
        m.due_set_at = stamp() if sides["winner"] == "document" else sides["uploaded_at"]
        bid.save(m)


def _when(row: Rec) -> str:
    return str(row.get("at") or "")[:19]  # the log writes `...Z`, a result `...+00:00`: the seconds place both


@router.get("/api/bids/{bid}/changes")
async def list_changes(bid: BidDep, ledger: LedgerDep) -> list[ChangeView]:
    rows = sorted([*ledger.corrections(), *document_rows(ledger), *due_rows(ledger)], key=_when, reverse=True)  # stable: ties keep the log's order
    return [ChangeView.model_validate(c) for c in rows]


@router.post("/api/bids/{bid}/changes/{change_id}/undo")
async def undo(bid: BidDep, ledger: LedgerDep, svc: Svc, *, change_id: str) -> Ok:
    if change_id == DUE_ID:
        switch_due(bid, ledger)
        svc.holder.notify_change(ledger)
        return Ok()
    if change_id.startswith(DOC_PREFIX):
        raise BadRequest("what a document changed cannot be undone as a whole; reject a link on the fact instead")
    ledger.undo(change_id, source="ui", on_overview=lambda record: arrange_ops.undo(bid, record))  # a stale move: Conflict, 409
    svc.holder.notify_change(ledger)
    return Ok()
