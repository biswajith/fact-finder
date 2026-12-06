"""Making an outline from the bid, and telling when it is out of date.

`scope` reads the three lists and the structure and fits the lists to it; `make` turns that into the record. Both are code
only. The model's placements (a later phase) go through `make` again with the same `Scoped`.

Fitting items to the structure. An item keeps the places that are somewhere in this outline: one of its parts, the whole
proposal, `none`, and a `volume:` place (the outline's own volume when it has one). A place naming a buyer part this outline
does not have (the customer's own sections replace the buyer's parts) is dropped, and an item left with none is not placed.
When a volume filters the structure, an item all of whose places are in another volume (a part of it, or `volume:<other>`)
is out of scope: it is not an item of this outline, only counted.

The fingerprint (`built_from`) is a sha256 (16 hex digits) of the structure's source, the volume, the parts, the excluded
count, and each item's key, text and places as the bid gives them, before any placement by the model.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from ..domain.records import Rec
from ..domain.types import Json
from ..ledger import Ledger
from ..matrix import View
from ..matrix.model import VOLUME
from .coverage import coverage
from .errors import OutlineError
from .lists import build_lists
from .model import LISTS, Item, Outline, OutlinePart, is_place, outline_id
from .structure import Structure, structure


@dataclass(frozen=True)
class Scoped:
    """The lists fitted to a structure: what an outline is built from."""

    volume: str
    structure: Structure
    items: tuple[Item, ...]  # as the bid gives them, none placed by the model
    out_of_scope: dict[str, int]
    excluded: int
    built_from: str


def _outside(place: str, volume: str, elsewhere: Collection[str]) -> bool:
    """Whether a place is in a volume other than `volume`."""
    return place in elsewhere or (place.startswith(VOLUME) and place != VOLUME + volume)


def _fit(item: Item, keys: Collection[str], *, volume: str, elsewhere: Collection[str]) -> Item | None:
    """The item as this outline has it, or None when it belongs to another volume."""
    if volume and item.places and all(_outside(p, volume, elsewhere) for p in item.places):
        return None
    kept = tuple(p for p in item.places if is_place(p, keys, volume))
    return replace(item, places=kept, placed_by=item.placed_by if kept else "")


def fit(items: Sequence[Item], struct: Structure, *, volume: str, view: View) -> tuple[tuple[Item, ...], dict[str, int]]:
    """The items of the outline, and how many of each list are out of scope (another volume's)."""
    keys = {p.key for p in struct.parts}
    elsewhere = {p.key for p in view.parts} - keys if volume else set()
    out: list[Item] = []
    gone = {name: 0 for name in LISTS}
    for item in items:
        fitted = _fit(item, keys, volume=volume, elsewhere=elsewhere)
        if fitted is None:
            gone[item.list] += 1
        else:
            out.append(fitted)
    return tuple(out), gone


def fingerprint(struct: Structure, items: Sequence[Item], *, volume: str, excluded: int) -> str:
    parts: list[Json] = [[p.key, p.title, p.limit, p.kind, [*p.criteria]] for p in struct.parts]
    rows: list[Json] = [[i.key, i.text, [*i.places]] for i in items]
    blob: Json = [struct.source, volume, parts, excluded, rows]
    return hashlib.sha256(json.dumps(blob, sort_keys=True).encode()).hexdigest()[:16]


def scope(ledger: Ledger, view: View, *, volume: str | None = None, sections: Sequence[str] | None = None) -> Scoped:
    """The structure (OutlineError when the input is bad or the matrix is not drafted) and the lists fitted to it."""
    struct = structure(view, volume=volume, sections=sections)
    chosen = volume or ""
    items, gone = fit(build_lists(ledger, view), struct, volume=chosen, view=view)
    excluded = len(view.excluded)
    return Scoped(chosen, struct, items, gone, excluded, fingerprint(struct, items, volume=chosen, excluded=excluded))


def make(basis: Scoped, *, about: str, internal: bool, created: str, items: Sequence[Item] | None = None,
         not_placed: Mapping[str, str] | None = None) -> Outline:
    """The record: from the bid's lists alone, or with the items after the model placed some (and why the rest are not).
    Its counts and ID are worked out here. `built_from` stays that of the bid."""
    final = tuple(items) if items is not None else basis.items
    parts = basis.structure.parts
    shell = Outline("", about, basis.volume, internal, basis.structure.source, parts, final, dict(not_placed or {}), basis.excluded,
                    dict(basis.out_of_scope), coverage(final, parts, volume=basis.volume), basis.built_from, created)
    return replace(shell, id=outline_id(shell.content()))


def is_stale(outline: Outline, ledger: Ledger, view: View) -> bool:
    """Whether the bid has changed since the outline was made: its fingerprint, worked out again from the bid as it is now
    (same volume, same customer sections), differs. An outline that can no longer be made (its volume is gone, or the matrix
    is not drafted) is out of date."""
    sections = [p.title for p in outline.parts] if outline.structure == "customer" else None
    try:
        now = scope(ledger, view, volume=outline.volume or None, sections=sections)
    except OutlineError:
        return True
    return now.built_from != outline.built_from
