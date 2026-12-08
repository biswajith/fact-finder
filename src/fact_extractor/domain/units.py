"""The units of a document: what a reader produces and the tagger renders."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .types import DocId, Kind, UnitId

BBox = tuple[float, float, float, float]

# The text of a picture unit: the model reads that a picture is there (and its alt text when the file gives one).
# What the picture shows is read apart, by `extract/pictures.py`, into `reading` units that follow it.
PICTURE_TEXT = "(picture)"

# How a workbook works (its formulas, input rules, shading and protection) is read by code and written as sentences
# that start with this, on one page after its last sheet (`read/workbook.py`, DECISIONS 1.17).
WORKBOOK_TEXT = "(workbook)"


# The one grammar of a unit ID (never prefixed with the document): sentence `p12.4`, heading `p12.h1`, table row `p12.t1r3`,
# picture `p12.f1` and a line read off it `p12.f1.2`.
UNIT_ID = re.compile(
    r"^p(?P<page>\d+)\.(?:(?P<sentence>\d+)|h(?P<heading>\d+)|t(?P<table>\d+)r(?P<row>\d+)|f(?P<picture>\d+)(?:\.(?P<line>\d+))?)$")
FAR = 10**9


def kind_of_id(uid: str) -> str:
    """What a unit is, from its ID alone: heading, table_row, picture, reading, or sentence (a list item looks like one);
    "" for an ID of no known shape. Works on stored citations, which carry no kind."""
    m = UNIT_ID.match(uid)
    if m is None:
        return ""
    if m["heading"]:
        return "heading"
    if m["table"]:
        return "table_row"
    if m["picture"]:
        return "reading" if m["line"] else "picture"
    return "sentence"


def picture_of(uid: str) -> str:
    """The picture a picture or reading unit belongs to (`p4.f1.3` and `p4.f1` give `p4.f1`); "" for any other unit."""
    m = UNIT_ID.match(uid)
    return f"p{m['page']}.f{m['picture']}" if m is not None and m["picture"] else ""


def id_position(cid: str) -> tuple[int, int, int, int, str]:
    """Sort key of a unit ID: page, number, then plain sentences before headings, table rows and pictures (a picture's
    reading lines after it) of the same number. Unknown shapes sort last."""
    m = UNIT_ID.match(cid)
    if not m:
        return (FAR, FAR, 9, 0, cid)
    page = int(m["page"])
    if m["sentence"]:
        return (page, int(m["sentence"]), 0, 0, "")
    if m["heading"]:
        return (page, int(m["heading"]), 1, 0, "")
    if m["picture"]:
        return (page, int(m["picture"]), 3, int(m["line"] or 0), "")
    return (page, int(m["table"]), 2, int(m["row"]), "")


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


@dataclass(frozen=True)
class Tagged:
    """The text the model reads (one `[id] text` line a unit) and the anchors it cites back to."""

    doc_id: DocId
    text: str
    anchors: Mapping[UnitId, Unit]  # insertion order = document order
    pages: int
