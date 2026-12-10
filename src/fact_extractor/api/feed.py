"""What the feeds are built from, shared by the routers that show them: the Changes page's rows for a document and for the due date,
the reading's progress, and how a moved value is counted in words. Not a router."""

from __future__ import annotations

from ..bid.manifest import Bid
from ..chat.bidrecord import DueSides, due_sides
from ..domain.records import Rec
from ..ledger import Ledger
from .services import Services
from .wire import ReadingView

DOC_PREFIX = "doc:"
DUE_ID = "due:"
_SHOWN = ("values", "replaced", "removed", "kept", "stale", "added", "settled", "raised", "corrections")


def document_rows(ledger: Ledger) -> list[Rec]:
    """One row for each document that has something to show (a team correction it was weighed against counts), worded like
    a ledger row but never undone as a whole."""
    return [{"id": f"{DOC_PREFIX}{e['doc_no']}", "op": "document", "source": "document", "at": e["at"], "fact_id": None,
             "undone": False, "undoable": False, "fields": e} for e in ledger.document_changes() if any(e[k] for k in _SHOWN)]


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
             "undoable": False, "description": words, "source": source, "fields": {"label": sides["label"], "title": title, "action": action}}]


def reading_of(svc: Services, bid: Bid) -> ReadingView | None:
    """How far the bid's running reading is (documents whose last step is done, of the documents it reports on), or None when no
    reading is running. The count comes from the job's own steps, as the run screen's does."""
    job = svc.jobs.running_job(bid.bid_id)
    if job is None:
        return None
    latest: dict[int, str] = {}  # each document the job reports on, with the status of its last "save" step
    for step in list(job.steps):
        no = step["doc_no"]
        if isinstance(no, int) and no > 0:
            latest[no] = str(step["status"]) if step["step"] == "save" else latest.get(no, "")
    return ReadingView(done=sum(1 for v in latest.values() if v in ("done", "reused")), of=len(latest))


def moved_count(values: list[Rec], *, key: bool = False) -> str:
    """"2 dates" (with `key`: "2 key dates") when every moved value is a date or a due time, else "3 values"."""
    n = len(values)
    dates = all(any(w in str(v.get("key", "")) for w in ("date", "due", "deadline")) for v in values)
    noun = ("key " if key else "") + "date" if dates else "value"
    return f"{n} {noun}{'' if n == 1 else 's'}"
