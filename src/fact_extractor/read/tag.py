"""Tagging: a document's units as the text the model reads, and the anchors it cites back to."""

from __future__ import annotations

from ..domain.types import UnitId
from ..domain.units import Document, Tagged, Unit
from .split import escape


def model_text(unit: Unit) -> str:
    """What the model reads of a unit: brackets escaped, and a table row's cells joined with ` ; ` (a `|`
    in the text primed the model to copy `|` into facts)."""
    text = unit.text.replace(" | ", " ; ") if unit.kind == "table_row" else unit.text
    return escape(text)


def tag(document: Document) -> Tagged:
    """`[id] text` for each unit, one line each, and the anchor of every ID (in document order)."""
    text = "".join(f"[{u.id}] {model_text(u)}\n" for u in document.units)
    anchors: dict[UnitId, Unit] = {u.id: u for u in document.units}
    return Tagged(document.doc_id, text, anchors, document.pages)
