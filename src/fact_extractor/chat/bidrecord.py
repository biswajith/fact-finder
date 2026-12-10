"""The bid's own record, as both chats read it: what the bid is (name, customer, created, team), when it is due and where that
comes from, each document and whether it was read, and how far the bid has got. Nothing here reads a document's contents or asks
a model. `bid_record` is the whole record (the bid chat's `get_bid` and the Bids-page chat's RECORD block); `bid_due` and `counts`
are the two pieces the shorter `list_bids` row shares with it.

The due date is the newest of the bid's details (the date typed) and a buyer document's, by the time it was typed or uploaded; with
no document stating one it is the typed date, else the Overview's value for `proposal.due` (`outline.gather.due_of`: the team's
value, a document's, or a call's or deal note's). `today` is a date given by
the caller (the local date when none is) so a question such as "due next month" is counted from a known day.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, NotRequired, TypedDict

from ..bid.details import stamp_due
from ..bid.labels import name_of
from ..bid.manifest import Bid, BidDocument, added_times, stamp
from ..domain.records import recs, text
from ..ledger import BadRequest, Ledger
from ..ledger.replay import State
from ..matrix import MatrixService
from ..outline import internal_fact_ids, latest_outline
from ..outline.gather import DUE_KEY, INTERNAL_PLAYBOOKS, due_of
from ..summaries.card_results import cards_of, read_all
from .card_state import DONE, STALE, document_marks, facts_by_id, freshness

DueSource = Literal["details", "documents", "team", "internal notes"]
Status = Literal["reading", "ready", "documents"]  # reading now; has facts; has no facts yet

_SOURCE: dict[str, DueSource] = {"team": "team", "document": "documents", "internal": "internal notes"}


class Overridden(TypedDict):
    value: str
    source: DueSource
    at: str  # when it was typed, or when the document was uploaded (UTC)


class Due(TypedDict):
    value: str  # as stored: YYYY-MM-DD from the bid's details, otherwise the text of the value
    source: DueSource
    fact_ids: list[str]  # the facts that state it; empty for details, the team's value and a value from internal notes
    status: str  # "typed" for the details; otherwise the value's status (decided, needs_review, ...)
    overridden: NotRequired[Overridden]  # the other date, when a typed date and a buyer document's were weighed by time
    why: NotRequired[str]  # how the newest was found, in words


class Counts(TypedDict):
    open_conflicts: int
    values_to_review: int


class Member(TypedDict):
    name: str
    role: str


class DocumentRow(TypedDict):
    no: int
    label: str
    file: str  # the name it was uploaded as
    type: str  # its playbook
    issue_number: int | None
    issue_date: str | None
    status: str  # uploaded, confirmed, extracting, extracted, failed
    error: str
    pages: int
    facts: int  # facts not deleted that it gave


class OutlineRow(TypedDict):
    id: str
    created: str
    parts: int


class Cards(TypedDict):
    stale: list[str]  # the titles of the Overview's cards whose answers rest on facts or documents that changed since they were written
    not_made: list[str]  # the titles of cards with no answer yet (a failed one counts)


class Progress(TypedDict):
    open_conflicts: int
    values_to_review: int
    matrix_drafted: bool
    latest_outline: OutlineRow | None
    cards: Cards


class BidRecord(TypedDict):
    id: str
    name: str
    customer: str
    created: str
    today: str
    status: Status
    due: Due | None
    team: list[Member]
    documents: list[DocumentRow]
    progress: Progress


def counts(state: State) -> Counts:
    """Open conflicts, and values the team has still to review."""
    return {"open_conflicts": sum(1 for c in state.conflicts if c["status"] == "open"),
            "values_to_review": sum(1 for v in state.values if v["status"] in ("needs_review", "under_review"))}


def _from_records(ledger: Ledger) -> Due | None:
    """The Overview's due value (`due_of`): the team's, a buyer document's, or a call's or deal note's; None when none."""
    docs = ledger.bid.manifest().documents
    state = ledger.state()
    buyer = [d for d in docs if d.playbook not in INTERNAL_PLAYBOOKS]
    found = due_of(state, buyer, internal_fact_ids(ledger))
    if found is None:
        return None
    value = state.value(DUE_KEY)
    ids = [text(found, "fact_id")] if text(found, "fact_id") else []
    return {"value": text(found, "value"), "source": _SOURCE[text(found, "source")], "fact_ids": ids,
            "status": text(value, "status") if value else ""}


def _newest_upload(ledger: Ledger) -> tuple[str, str]:
    """When the newest buyer document that states a due date was uploaded, and its name; ("", "") when there is none or no
    time was kept (`added_times`)."""
    m = ledger.bid.manifest()
    times = added_times(ledger.bid, m)
    stating = {text(f, "doc_id") for f in ledger.state().visible() if text(f, "key") == DUE_KEY and text(f, "value")}
    found = [(times[d.doc_id], name_of(d)) for d in m.documents
             if d.doc_id in stating and d.playbook not in INTERNAL_PLAYBOOKS and d.doc_id in times]
    return max(found, default=("", ""))


class DueSides(TypedDict):
    """A due date typed in the bid's details and a buyer document's, and which one is the newest."""

    typed: str
    typed_at: str
    document: Due  # what the buyer's documents say
    label: str  # the newest document stating a due date
    uploaded_at: str  # when that document was uploaded
    winner: Literal["typed", "document"]


def due_sides(ledger: Ledger) -> DueSides | None:
    """Both sides of a due date that was typed and that a buyer document states, each with its time, and which is newer: the
    last discovered date wins (the owner's rule of 2026-12-09), by the time the date was typed and the time the document was
    uploaded (not the date printed on it). None when the date was not typed, no time was kept for it or for the document, or
    the documents give none: the typed date then stands alone."""
    m = ledger.bid.manifest()
    if not m.due or not m.due_set_at:
        return None
    document = _from_records(ledger)
    uploaded, label = _newest_upload(ledger)
    if document is None or document["source"] != "documents" or not uploaded:
        return None
    return {"typed": m.due, "typed_at": m.due_set_at, "document": document, "label": label, "uploaded_at": uploaded,
            "winner": "typed" if m.due_set_at > uploaded else "document"}


def switch_due(ledger: Ledger) -> None:
    """Take the other date: the typed date stamped now (newest again), or stamped as of the document's upload (a tie goes to the
    document). BadRequest when the two no longer compete."""
    sides = due_sides(ledger)
    if sides is None:
        raise BadRequest("the due date is not decided between a typed date and a document's any more")
    stamp_due(ledger.bid, stamp() if sides["winner"] == "document" else sides["uploaded_at"])


def bid_due(ledger: Ledger) -> Due | None:
    """The bid's due date and where it comes from; None when nothing gives one. A date typed in the bid's details and a buyer
    document's compete by time, the newest wins (`due_sides`); `overridden` then says the other value and `why` how it was
    decided, so "the addendum uploaded on 3 Dec replaced the date typed on 1 Dec" can be said. A typed date with no time kept
    wins over everything. Else the Overview's value, whose source is the team, a document of the buyer, or internal notes (named
    as such, never by document)."""
    typed = ledger.bid.manifest().due
    sides = due_sides(ledger)
    if sides is not None and sides["winner"] == "document":
        out = sides["document"]
        out["overridden"] = {"value": sides["typed"], "source": "details", "at": sides["typed_at"]}
        out["why"] = f"{sides['label']} was uploaded on {sides['uploaded_at'][:10]}, after the date was typed on {sides['typed_at'][:10]}"
        return out
    if typed:
        out = {"value": typed, "source": "details", "fact_ids": [], "status": "typed"}
        if sides is not None:
            out["overridden"] = {"value": sides["document"]["value"], "source": "documents", "at": sides["uploaded_at"]}
            out["why"] = f"the date was typed on {sides['typed_at'][:10]}, after {sides['label']} was uploaded on {sides['uploaded_at'][:10]}"
        return out
    return _from_records(ledger)


def _document(d: BidDocument, facts: dict[str, int]) -> DocumentRow:
    return {"no": d.no, "label": d.label, "file": d.file_name, "type": d.playbook, "issue_number": d.issue_number,
            "issue_date": d.issue_date, "status": d.status, "error": d.error, "pages": d.pages, "facts": facts.get(d.doc_id, 0)}


def _facts_by_document(state: State) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in state.visible():
        out[text(f, "doc_id")] = out.get(text(f, "doc_id"), 0) + 1
    return out


def _latest_outline(bid: Bid) -> OutlineRow | None:
    found = latest_outline(bid.paths)
    if found is None:
        return None
    return {"id": text(found, "id"), "created": text(found, "created"), "parts": len(recs(found, "parts"))}


def _cards(ledger: Ledger) -> Cards:
    """Where the Overview's written cards stand now (the outline card is drawn by code and is neither)."""
    bid = ledger.bid
    facts, docs, results = facts_by_id(ledger), document_marks(bid), read_all(bid)
    found = [(c.title, freshness(c, results.get(c.id), facts=facts, documents=docs).state) for c in cards_of(bid) if c.runs]
    return {"stale": [t for t, st in found if st == STALE], "not_made": [t for t, st in found if st not in (DONE, STALE)]}


def bid_record(ledger: Ledger, matrix: MatrixService, *, reading: bool = False,
               today: date | None = None) -> BidRecord:
    """The whole record of the bid. `reading`: its documents are being read now (the app knows; the files do not)."""
    bid = ledger.bid
    m = bid.manifest()
    state = ledger.state()
    by_doc = _facts_by_document(state)
    n = counts(state)
    progress: Progress = {**n, "matrix_drafted": bool(matrix.view(ledger).blocks), "latest_outline": _latest_outline(bid),
                          "cards": _cards(ledger)}
    status: Status = "reading" if reading else "ready" if sum(by_doc.values()) else "documents"
    return {"id": m.bid_id, "name": m.name, "customer": m.customer, "created": m.created, "today": (today or date.today()).isoformat(),
            "status": status, "due": bid_due(ledger),
            "team": [{"name": text(t, "name"), "role": text(t, "role")} for t in m.team],
            "documents": [_document(d, by_doc) for d in m.documents], "progress": progress}
