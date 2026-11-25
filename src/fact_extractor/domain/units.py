"""The units of a document: what a reader produces and the tagger renders."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .types import DocId, Kind, UnitId

BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class SourceUnit:
    """A unit of text a caller or a reader supplies, with its own key (returned unchanged)."""

    key: str
    text: str
    kind: Kind
    page: int  # 1-based; 1 for formats with no pages
    page_label: str
    section: str
    speaker: str = ""
    side: str = ""


@dataclass(frozen=True)
class Unit:
    """One unit with its short ID: a sentence, heading, list item or table row."""

    id: UnitId
    kind: Kind
    text: str  # as written; a table row keeps ` | ` between its cells
    page: int
    page_label: str
    section: str
    bbox: BBox | None = None
    speaker: str = ""  # who said it (transcripts); "" elsewhere
    side: str = ""  # "buyer", "ours", "other", "unknown" or "" (not a spoken source)


@dataclass(frozen=True)
class Document:
    """A read file: its units in document order."""

    doc_id: DocId
    units: tuple[Unit, ...]
    pages: int
    source_name: str = ""

    def by_id(self) -> dict[UnitId, Unit]:
        return {u.id: u for u in self.units}


@dataclass(frozen=True)
class Tagged:
    """The text the model reads (one `[id] text` line a unit) and the anchors it cites back to."""

    doc_id: DocId
    text: str
    anchors: Mapping[UnitId, Unit]  # insertion order = document order
    pages: int
