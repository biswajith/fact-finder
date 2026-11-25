"""The data of the domain: units, documents, facts, conflicts and their IDs. No IO, no model."""

from __future__ import annotations

from .categories import CATEGORIES, FLAGS
from .facts import Citation, Conflict, ConflictOption, ConflictOrigin, Fact, LedgerEntry, Relation, Value
from .ids import conflict_id, contradiction_id, fact_id, group_id, pair_id, relation_id
from .types import BidId, ConflictId, DocId, FactId, GroupId, Json, Kind, PairId, RelationId, Status, UnitId
from .units import BBox, Document, SourceUnit, Tagged, Unit
from .usage import Usage

__all__ = [
    "BBox", "BidId", "CATEGORIES", "Citation", "Conflict", "ConflictId", "ConflictOption", "ConflictOrigin",
    "DocId", "Document", "FLAGS", "Fact", "FactId", "GroupId", "Json", "Kind", "LedgerEntry", "PairId",
    "Relation", "RelationId", "SourceUnit", "Status", "Tagged", "Unit", "UnitId", "Usage", "Value",
    "conflict_id", "contradiction_id", "fact_id", "group_id", "pair_id", "relation_id",
]
