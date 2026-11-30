"""Facts, citations, relations, values, conflicts and the ledger of changes (data only)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from .types import BidId, ConflictId, DocId, FactId, GroupId, Json, RelationId, Status, UnitId
from .units import BBox

ConflictOrigin = Literal["check", "xref", "relate", "ladder", "pair", "consistency", "key", "raised"]
ConflictStatus = Literal["open", "resolved"]


@dataclass(frozen=True)
class Citation:
    """A cited unit: the pair (doc_id, id) plus where it stands in the document."""

    doc_id: DocId
    id: UnitId
    page: int
    page_label: str
    section: str
    text: str
    bbox: BBox | None = None
    speaker: str = ""
    side: str = ""


@dataclass(frozen=True)
class Fact:
    fact_id: FactId
    doc_id: DocId
    category: str
    text: str
    citations: tuple[Citation, ...]
    flags: tuple[str, ...] = ()
    status: Status = "valid"
    problems: tuple[str, ...] = ()
    note: str = ""
    group_id: GroupId | None = None
    key: str = ""  # the key of the value it states, "" when it states none


@dataclass(frozen=True)
class Relation:
    """One unit of a later document that replaces, removes, adds to, clarifies, confirms or disagrees with one of an earlier one."""

    id: RelationId
    kind: str
    from_doc: DocId
    from_unit: UnitId
    to_doc: DocId
    to_unit: UnitId


@dataclass(frozen=True)
class Value:
    """The one current value of a key, settled from every fact that states it."""

    key: str
    value: str
    kind: str
    status: str
    sources: tuple[FactId, ...] = ()


@dataclass(frozen=True)
class ConflictOption:
    """One way to settle a conflict. `changes` are the ledger changes choosing it makes (`edit`, `delete`, `set_value`);
    an option that promises something in its words carries the change that does it (DECISIONS 9.14)."""

    label: str
    changes: tuple[Mapping[str, Json], ...] = ()
    text: str = ""
    citation: Mapping[str, Json] | None = None
    question: bool = False  # the option is to ask the buyer; it changes nothing


@dataclass(frozen=True)
class Conflict:
    id: ConflictId
    origin: ConflictOrigin
    kind: str
    title: str
    fact_ids: tuple[FactId, ...]
    options: tuple[ConflictOption, ...] = ()
    status: ConflictStatus = "open"
    resolution: str | None = None
    text: str = ""
    bid_id: BidId | None = None
    description: str = ""
    reason: str = ""  # the word the ID is made from (document conflicts only)
    doc_id: str = ""  # the document whose statement raised it
    closed_by: str = ""  # a later buyer document that settled it
    note: str = ""
    acknowledged: str = ""


@dataclass(frozen=True)
class LedgerEntry:
    """One line of the append-only log of the customer's changes."""

    id: str
    op: str
    at: str
    source: str  # who made the change: ui, chat, ...
    reason: str = ""
    payload: Mapping[str, Json] | None = None
