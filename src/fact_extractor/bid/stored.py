"""One document's stored result, read for the bid: its facts, units, labels, relations, alignment and report."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.records import Rec, rec_list
from ..domain.units import Tagged
from ..store import Layout, ResultPaths, load_tagged, read_json_or
from .manifest import BidDocument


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
