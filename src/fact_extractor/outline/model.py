"""What an outline is made of: items (a requirement, a criterion or a pass/fail condition), the parts they go in, and the
stored record.

Pure data. The record is JSON in and out like the matrix's; its ID hashes its content (`o_` and ten hex digits), as a
table's does.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection
from dataclasses import dataclass, field

from ..domain.records import Rec, flag, number, recs, strs, sub, text
from ..matrix.model import NONE, VOLUME, WHOLE

LISTS = ("requirement", "criterion", "gate")
SOURCES = ("buyer", "customer", "none")  # where the structure came from
KINDS = ("section", "form")


@dataclass(frozen=True)
class Item:
    """One thing the outline must account for."""

    key: str  # unique: `row:<matrix row key>`, `fact:<fact ID>`, `criterion:<words>`, `gate:<fact ID>`
    list: str  # one of LISTS
    ref: str  # the buyer's ID or label; the fact's ID for an item read from a fact
    text: str
    fact_ids: tuple[str, ...]
    units: tuple[str, ...]  # the row's units ("d2:p8.5"); none for an item read from a fact
    priority: str  # "mandatory", "desirable" or ""
    source: str  # "matrix" (a row, or a criterion of a part) or "fact" (a fact no row holds, or a gate)
    places: tuple[str, ...] = ()  # part keys, `whole`, `volume:<v>`, `none`
    placed_by: str = ""  # "matrix", "model", or "" (not placed yet)

    def to_json(self) -> Rec:
        return {"key": self.key, "list": self.list, "ref": self.ref, "text": self.text, "fact_ids": [*self.fact_ids],
                "units": [*self.units], "priority": self.priority, "source": self.source, "places": [*self.places],
                "placed_by": self.placed_by}

    @classmethod
    def from_json(cls, raw: Rec) -> Item:
        return cls(text(raw, "key"), text(raw, "list"), text(raw, "ref"), text(raw, "text"), tuple(strs(raw, "fact_ids")),
                   tuple(strs(raw, "units")), text(raw, "priority"), text(raw, "source"), tuple(strs(raw, "places")),
                   text(raw, "placed_by"))


@dataclass(frozen=True)
class OutlinePart:
    key: str
    volume: str
    label: str
    title: str
    kind: str  # "section" (to write) or "form" (to complete and return)
    limit: str
    cite: str
    criteria: tuple[str, ...] = ()

    def to_json(self) -> Rec:
        return {"key": self.key, "volume": self.volume, "label": self.label, "title": self.title, "kind": self.kind,
                "limit": self.limit, "cite": self.cite, "criteria": [*self.criteria]}

    @classmethod
    def from_json(cls, raw: Rec) -> OutlinePart:
        return cls(text(raw, "key"), text(raw, "volume"), text(raw, "label"), text(raw, "title"), text(raw, "kind"),
                   text(raw, "limit"), text(raw, "cite"), tuple(strs(raw, "criteria")))


@dataclass(frozen=True)
class Outline:
    id: str
    about: str
    volume: str  # "" for every volume
    internal: bool
    structure: str  # one of SOURCES
    parts: tuple[OutlinePart, ...]
    items: tuple[Item, ...]
    not_placed: dict[str, str] = field(default_factory=dict)  # item key -> why
    excluded: int = 0  # matrix rows the team excluded: counted, not items
    out_of_scope: dict[str, int] = field(default_factory=dict)  # list -> items of another volume
    coverage: Rec = field(default_factory=dict)
    built_from: str = ""
    created: str = ""

    def to_json(self) -> Rec:
        return {"id": self.id, **self.content()}

    def content(self) -> Rec:
        """Everything but the ID: what the ID hashes."""
        gone: Rec = {k: v for k, v in self.out_of_scope.items()}
        why: Rec = {k: v for k, v in self.not_placed.items()}
        return {"about": self.about, "volume": self.volume, "internal": self.internal, "structure": self.structure,
                "parts": [p.to_json() for p in self.parts], "items": [i.to_json() for i in self.items], "not_placed": why,
                "excluded": self.excluded, "out_of_scope": gone, "coverage": self.coverage, "built_from": self.built_from,
                "created": self.created}

    @classmethod
    def from_json(cls, raw: Rec) -> Outline:
        return cls(text(raw, "id"), text(raw, "about"), text(raw, "volume"), flag(raw, "internal"), text(raw, "structure"),
                   tuple(OutlinePart.from_json(p) for p in recs(raw, "parts")), tuple(Item.from_json(i) for i in recs(raw, "items")),
                   {k: v for k, v in sub(raw, "not_placed").items() if isinstance(v, str)},
                   number(raw, "excluded"), {k: number(sub(raw, "out_of_scope"), k) for k in sub(raw, "out_of_scope")},
                   sub(raw, "coverage"), text(raw, "built_from"), text(raw, "created"))


def outline_id(content: Rec) -> str:
    """`o_` and ten hex digits of the content's hash, as a table's ID is made."""
    return "o_" + hashlib.sha1(json.dumps(content, sort_keys=True).encode()).hexdigest()[:10]


def is_place(place: str, part_keys: Collection[str], volume: str = "") -> bool:
    """Whether `place` is somewhere this outline can put an item: one of its parts, the whole proposal, outside the
    proposal, or a volume (the outline's own when it has one; any when it has none)."""
    if place in (WHOLE, NONE) or place in part_keys:
        return True
    return place.startswith(VOLUME) and (not volume or place == VOLUME + volume)
