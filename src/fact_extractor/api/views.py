"""Records into wire models: the few places where a stored record is shaped for the pages."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .. import playbooks
from ..bid import intake
from ..bid.labels import name_of
from ..bid.manifest import Bid, BidDocument
from ..bid.order import issue_order
from ..domain import words
from ..domain.records import Rec
from ..domain.units import kind_of_id, picture_of
from ..ledger import listing
from ..ledger.clash import Clash
from .wire import BidView, ClashView, DocumentView, FactDocument, FactView


def clash_view(c: Clash) -> ClashView:
    return ClashView(a=c.a, b=c.b, why=c.why, reason=words.clash_reason(c.why))


def document_view(d: BidDocument) -> DocumentView:
    """A document of the manifest with what is still missing before it may be read."""
    shown = {k: v for k, v in d.to_json().items() if k != "prompts"}  # an internal record, not part of the API
    return DocumentView.model_validate({**shown, "run": d.result, "missing": intake.ready(d)})


def bid_view(bid: Bid) -> BidView:
    m = bid.manifest()
    pbs = [{"name": pb.name, "description": pb.description, "role": pb.role, "spoken": pb.spoken, "level": pb.level,
            "visibility": pb.visibility, "calls": list(pb.calls), "votes": pb.votes, "label": pb.label} for pb in playbooks.all()]
    head = {k: v for k, v in m.to_json().items() if k != "documents"}
    team = [{"name": str(t.get("name", "")), "role": str(t.get("role", ""))} for t in m.team]
    return BidView.model_validate({
        **head, "team": team, "documents": [document_view(d).model_dump() for d in m.documents],
        "order": [d.doc_id for d in issue_order(m)], "playbooks": pbs,
        "run": f"_bids/{bid.bid_id}" if bid.paths.facts.is_file() else ""})


def fact_view(rec: Rec) -> FactView:
    """A fact for the pages; each citation says what its unit is (and a picture's or reading's picture), from its ID."""
    view = FactView.model_validate(listing.with_computed(rec))
    for c in view.citations:
        c.kind, c.picture = kind_of_id(c.id), picture_of(c.id)
    return view


def fact_views(recs: Sequence[Rec]) -> list[FactView]:
    return [fact_view(r) for r in recs]


def bid_pdf(bid: Bid, d: BidDocument) -> Path | None:
    """The uploaded PDF of a document of the bid; None when it is another kind of file."""
    path = bid.paths.file(d.file)
    return path if d.file.lower().endswith(".pdf") and path.is_file() else None


def fact_documents(bid: Bid) -> list[FactDocument]:
    """The documents the bid's facts come from, in issue order."""
    out = []
    for d in issue_order(bid.manifest()):
        if d.result:
            pb = playbooks.load(d.playbook)
            out.append(FactDocument(no=d.no, doc_id=d.doc_id, label=name_of(d), file_name=d.file_name, playbook=d.playbook, level=pb.level,
                                    visibility=pb.visibility, issue_date=d.issue_date, issue_number=d.issue_number,
                                    has_pdf=bid_pdf(bid, d) is not None))
    return out
