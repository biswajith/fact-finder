"""One document's stored result, read for the bid: its facts, units, labels, relations, alignment and report."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, rec_list
from ..domain.units import Tagged, Unit
from ..store import Layout, ResultPaths, load_tagged, read_json_or
from .manifest import Bid, BidDocument


@dataclass(frozen=True)
class Stored:
    """The result a document of the bid was extracted to (`_docs/<doc>/<result>/`)."""

    doc_id: str
    paths: ResultPaths

    def facts(self) -> list[Rec]:
        return rec_list(read_json_or(self.paths.facts, []))

    def labels(self) -> list[Rec]:
        return rec_list(read_json_or(self.paths.labels, []))

    def unit_rows(self) -> list[Rec]:
        return rec_list(read_json_or(self.paths.units, []))

    def relations(self) -> Rec:
        raw = read_json_or(self.paths.relations, {})
        return raw if isinstance(raw, dict) else {}

    def alignment(self) -> Rec:
        raw = read_json_or(self.paths.alignment, {})
        return raw if isinstance(raw, dict) else {}

    def report(self) -> Rec:
        raw = read_json_or(self.paths.report, {})
        return raw if isinstance(raw, dict) else {}

    def tagged(self) -> Tagged | None:
        return load_tagged(self.paths, self.doc_id)


def stored_of(layout: Layout, doc: BidDocument) -> Stored | None:
    """The stored result of an extracted document; None for one that is not."""
    if not doc.result:
        return None
    paths = layout.result(doc.doc_id, doc.result)
    return Stored(doc.doc_id, paths) if paths.facts.is_file() else None


def units_by_no(bid: Bid) -> Callable[[int], Sequence[Unit]]:
    """The stored units of each read document of the bid, by its number, read once; none for one gone or not read."""
    seen: dict[int, Sequence[Unit]] = {}

    def get(no: int) -> Sequence[Unit]:
        if no not in seen:
            try:
                stored = stored_of(bid.layout, bid.document(no))
            except KeyError:
                stored = None
            tagged = stored.tagged() if stored is not None else None
            seen[no] = list(tagged.anchors.values()) if tagged is not None else []
        return seen[no]
    return get


def used_elsewhere(bid: Bid, doc: BidDocument) -> bool:
    """Whether another bid names the stored result of `doc`: a reading is reused by every bid that holds the same file, so a
    change to it must not be written in place."""
    for other in bid.layout.bid_ids():
        if other == bid.bid_id:
            continue
        try:
            docs = Bid(bid.layout, other).manifest().documents
        except (OSError, ValueError):
            continue
        if any(o.doc_id == doc.doc_id and o.result == doc.result for o in docs):
            return True
    return False
