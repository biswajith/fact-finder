"""The data of the domain: units, documents, facts, conflicts and their IDs. No IO, no model."""

from __future__ import annotations

from .categories import CATEGORIES, FLAGS
from .facts import Conflict, ConflictOption, ConflictOrigin
from .ids import conflict_id, contradiction_id, fact_id, group_id, pair_id, relation_id
from .types import BidId, ConflictId, DocId, FactId, GroupId, Json, Kind, PairId, RelationId, UnitId
from .units import BBox, Document, SourceUnit, Tagged, Unit
from .usage import Usage

__all__ = [
    "BBox", "BidId", "CATEGORIES", "Conflict", "ConflictId", "ConflictOption", "ConflictOrigin", "DocId", "Document",
    "FLAGS", "FactId", "GroupId", "Json", "Kind", "PairId", "RelationId", "SourceUnit", "Tagged", "Unit", "UnitId", "Usage",
    "conflict_id", "contradiction_id", "fact_id", "group_id", "pair_id", "relation_id",
]
