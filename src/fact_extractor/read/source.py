"""Giving a caller's own units their short IDs: `p3.7`, `p3.h1`, `p3.t1r2`, `p3.f1`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..domain.types import DocId, UnitId
from ..domain.units import Document, SourceUnit, Unit

# A page with more units than this is cut into several pages for the model's IDs, so that a document
# with no pages (everything on page 1) is still sent in calls of a sensible size.
MAX_UNITS_PER_PAGE = 40


class _Numbering:
    """The counters of the page being numbered."""

    def __init__(self) -> None:
        self.page_no = 0
        self.run_page: int | None = None
        self.in_page = 0
        self.sentences = self.headings = self.tables = self.rows = self.pictures = 0
        self.prev_was_row = False

    def place(self, unit: SourceUnit) -> None:
        """Start a new page when the caller's page changes or the page is full."""
        if unit.page != self.run_page or self.in_page >= MAX_UNITS_PER_PAGE:
            self.page_no += 1
            self.run_page = unit.page
            self.in_page = 0
            self.sentences = self.headings = self.tables = self.rows = self.pictures = 0
            self.prev_was_row = False
        self.in_page += 1

    def next_id(self, kind: str) -> str:
        if kind == "heading":
            self.headings += 1
            self.prev_was_row = False
            return f"p{self.page_no}.h{self.headings}"
        if kind == "picture":  # its own counter: a picture never moves the IDs of the text around it
            self.pictures += 1
            self.prev_was_row = False
            return f"p{self.page_no}.f{self.pictures}"
        if kind == "table_row":
            if not self.prev_was_row:
                self.tables += 1
                self.rows = 0
            self.rows += 1
            self.prev_was_row = True
            return f"p{self.page_no}.t{self.tables}r{self.rows}"
        self.sentences += 1  # sentence, list_item
        self.prev_was_row = False
        return f"p{self.page_no}.{self.sentences}"


def number_units(doc_id: str, source: Sequence[SourceUnit], source_name: str = "", *,
                 refs: Mapping[str, str] | None = None) -> tuple[Document, dict[UnitId, str]]:
    """The document of `source`, and the map from each short ID to the caller's key.

    One unit is one anchor: the text is never split or merged. Units with no text are skipped; a duplicate
    key raises ValueError. Units are taken in the order given; each run of units on the same `page` is one
    page, and a long run is cut into pages of MAX_UNITS_PER_PAGE. The anchor's `page` is that page number,
    its `page_label` and `section` the caller's (a heading with no section is its own). `refs` gives a picture
    unit, by its key, its place in the file (`Unit.ref`).
    """
    numbering = _Numbering()
    units: list[Unit] = []
    id_to_key: dict[UnitId, str] = {}
    seen: set[str] = set()
    for u in source:
        text = u.text.strip()
        if not text:
            continue
        if u.key in seen:
            raise ValueError(f"duplicate unit key {u.key!r}")
        seen.add(u.key)
        numbering.place(u)
        uid = UnitId(numbering.next_id(u.kind))
        section = " ".join(u.section.split())
        if u.kind == "heading" and not section:
            section = " ".join(text.split())
        ref = (refs or {}).get(u.key, "")
        units.append(Unit(uid, u.kind, text, numbering.page_no, u.page_label, section, None, u.speaker, u.side, ref))
        id_to_key[uid] = u.key
    return Document(DocId(doc_id), tuple(units), numbering.page_no, source_name), id_to_key
