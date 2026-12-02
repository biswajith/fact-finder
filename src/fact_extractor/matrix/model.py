"""What the compliance matrix is made of: blocks of the buyer's documents, parts of the proposal, and rows.

Pure data. A block and a part are keyed by the buyer's own label (with the document's lineage), so a decision about one
survives a re-read and a reissue; a model-made ID would not.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.records import Rec, number, strs, text

KINDS = ("instructions", "scope", "evaluation", "buyer form", "return form", "contract", "rules", "schedule", "background")
# The kinds whose facts become rows. A background block's requirements are rows too (a go-live date in "Current
# situation"), but nothing about the block says where they are answered.
ROW_KINDS = ("instructions", "scope", "buyer form", "return form", "contract")
FACT_ROW_KINDS = ("instructions", "scope", "buyer form")  # kinds where each binding fact is a row of its own
ROW_CODES = ("R", "S", "G", "X", "C")  # the buyer facts that bind the proposer
BACKGROUND_CODES = ("R", "G", "X")

WHOLE = "whole"  # the whole proposal
NONE = "none"  # answered by no part of the proposal: not in the (buyer-facing) matrix
VOLUME = "volume:"  # prefix: the whole of one volume

ANSWERS = ("comply", "partial", "exception", "roadmap")


def compact(s: str) -> str:
    """Letters and digits only, lower case: how labels are compared with the text they sit in."""
    return re.sub(r"[^0-9a-z]+", "", s.lower())


@dataclass(frozen=True)
class Block:
    key: str  # "<lineage>|<label>"
    doc_no: int
    label: str
    kind: str
    start: str  # the unit where it starts
    units: tuple[str, ...]  # its units, in order
    problems: tuple[str, ...] = ()

    def to_json(self) -> Rec:
        return {"key": self.key, "doc_no": self.doc_no, "label": self.label, "kind": self.kind, "start": self.start,
                "units": [*self.units], "problems": [*self.problems]}

    @classmethod
    def from_json(cls, raw: Rec) -> Block:
        return cls(text(raw, "key"), number(raw, "doc_no") or 0, text(raw, "label"), text(raw, "kind"), text(raw, "start"),
                   tuple(strs(raw, "units")), tuple(strs(raw, "problems")))


@dataclass(frozen=True)
class Part:
    """A part of the proposal the buyer prescribes (a volume's section, a tab, a form returned in the proposal)."""

    key: str  # "<volume> / <label>", or the label when there is no volume
    volume: str
    label: str
    title: str
    limit: str  # in the buyer's words; "" when none was given or it could not be checked
    doc_no: int
    cite: str  # the unit that names it
    criteria: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()
    also: tuple[str, ...] = ()  # keys of the same part as another document names it; not stored, set when read

    def to_json(self) -> Rec:
        return {"key": self.key, "volume": self.volume, "label": self.label, "title": self.title, "limit": self.limit,
                "doc_no": self.doc_no, "cite": self.cite, "criteria": [*self.criteria], "problems": [*self.problems]}

    @classmethod
    def from_json(cls, raw: Rec) -> Part:
        return cls(text(raw, "key"), text(raw, "volume"), text(raw, "label"), text(raw, "title"), text(raw, "limit"),
                   number(raw, "doc_no") or 0, text(raw, "cite"), tuple(strs(raw, "criteria")), tuple(strs(raw, "problems")))


def part_key(volume: str, label: str) -> str:
    return f"{volume} / {label}" if volume else label


def unit_ref(doc_no: int, uid: str) -> str:
    """A unit across the bid's documents: `d2:p8.5`."""
    return f"d{doc_no}:{uid}"


def split_ref(ref: str) -> tuple[int, str]:
    """`d2:p8.5` to (2, "p8.5")."""
    doc, uid = ref[1:].split(":", 1)
    return int(doc), uid


def place_list(parts: Sequence[Part]) -> list[tuple[str, str, str]]:
    """Every place a row can be answered in, in outline order: (code, target, words). The codes are what the model
    names a place by (P1, W1, ALL, NONE); the words are what a person reads."""
    out = [(f"P{i}", p.key, f"{p.key}: {p.title}" if p.title and p.title not in p.key else p.key)
           for i, p in enumerate(parts, 1)]
    volumes = list(dict.fromkeys(p.volume for p in parts if p.volume))
    out += [(f"W{i}", VOLUME + v, f"All of {v}") for i, v in enumerate(volumes, 1)]
    return out + [("ALL", WHOLE, "Whole proposal"), ("NONE", NONE, "Not in the proposal")]


@dataclass(frozen=True)
class Place:
    """Where something is answered, and why we think so."""

    targets: tuple[str, ...]  # part keys, `whole`, `volume:<volume>`, or (`none`,)
    status: str  # "confirmed" (a person), "cited" (a unit of the RFP the model points to), "suggested", "" (unknown)
    cite: str = ""  # "d<no>:<unit>" the model points to


NOWHERE = Place((), "")


@dataclass(frozen=True)
class Row:
    key: str
    block: str  # the block's key
    doc_no: int
    ref: str  # the buyer's ID (M-1) or the block label
    text: str
    units: tuple[str, ...]  # "<doc_no>:<unit>" it comes from, the first one first
    fact_ids: tuple[str, ...] = ()
    priority: str = ""  # "mandatory", "desirable" or ""
    origin: str = "fact"  # "fact", "form row", "form", "contract"
    terms: tuple[str, ...] = ()  # a contract row's terms worth reading
    page: int = 0
    place: Place = NOWHERE
    answer: str = ""
    comment: str = ""
    source: str = ""  # the buyer's words: the unit the row comes from
