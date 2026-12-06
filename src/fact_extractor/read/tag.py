"""Tagging: a document's units as the text the model reads, and the anchors it cites back to."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

from ..domain.types import UnitId
from ..domain.units import Document, Tagged, Unit
from .split import escape


def model_text(unit: Unit) -> str:
    """What the model reads of a unit: brackets escaped, and a table row's cells joined with ` ; ` (a `|`
    in the text primed the model to copy `|` into facts)."""
    text = unit.text.replace(" | ", " ; ") if unit.kind == "table_row" else unit.text
    return escape(text)


def _lines(units: Sequence[Unit], roles: Mapping[str, str]) -> str:
    """`[id] text` for each unit, one line each, with the role line of a block (`== label · kind`) on the line before the unit
    that starts it."""
    return "".join(f"{roles[u.id]}\n[{u.id}] {model_text(u)}\n" if u.id in roles else f"[{u.id}] {model_text(u)}\n" for u in units)


def tag(document: Document) -> Tagged:
    """`[id] text` for each unit, one line each, and the anchor of every ID (in document order)."""
    anchors: dict[UnitId, Unit] = {u.id: u for u in document.units}
    return Tagged(document.doc_id, _lines(document.units, {}), anchors, document.pages)


def with_roles(tagged: Tagged, roles: Mapping[str, str]) -> Tagged:
    """The tagged document with a role line before each unit in `roles` (a block's start). The units, their IDs and the
    anchors are the same, so what is read from the text and stored is unchanged; with no roles it is the document itself."""
    if not roles:
        return tagged
    return dataclasses.replace(tagged, text=_lines([*tagged.anchors.values()], roles))
