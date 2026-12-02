"""The units of a document: what a reader produces and the tagger renders."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .types import DocId, Kind, UnitId

BBox = tuple[float, float, float, float]

# The text of a picture unit: the model reads that a picture is there (and its alt text when the file gives one).
# What the picture shows is not read in this version (DECISIONS 1.15).
PICTURE_TEXT = "(picture)"


_ID_SHAPE = re.compile(r"^p\d+\.(?:(h)\d+|(t)\d+r\d+|(f\d+)(\.\d+)?|\d+)$")


def kind_of_id(uid: str) -> str:
    """What a unit is, from its ID alone: heading, table_row, picture, reading, or sentence (a list item looks like one);
    "" for an ID of no known shape. Works on stored citations, which carry no kind."""
    m = _ID_SHAPE.match(uid)
    if m is None:
        return ""
    if m.group(1):
        return "heading"
    if m.group(2):
        return "table_row"
    if m.group(3):
        return "reading" if m.group(4) else "picture"
    return "sentence"


def picture_of(uid: str) -> str:
    """The picture a picture or reading unit belongs to (`p4.f1.3` and `p4.f1` give `p4.f1`); "" for any other unit."""
    m = _ID_SHAPE.match(uid)
    return uid.split(".")[0] + "." + m.group(3) if m is not None and m.group(3) else ""


def picture_text(alt: str = "") -> str:
    """The text of a picture unit with this alt text."""
    alt = " ".join(alt.split())
    return f"(picture: {alt})" if alt else PICTURE_TEXT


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
    """One unit with its short ID: a sentence, heading, list item, table row or picture."""

    id: UnitId
    kind: Kind
    text: str  # as written; a table row keeps ` | ` between its cells
    page: int
    page_label: str
    section: str
    bbox: BBox | None = None
    speaker: str = ""  # who said it (transcripts); "" elsewhere
    side: str = ""  # "buyer", "ours", "other", "unknown" or "" (not a spoken source)
    ref: str = ""  # a Word picture's part in the file (`word/media/image3.png`); a PDF picture is placed by page and bbox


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
