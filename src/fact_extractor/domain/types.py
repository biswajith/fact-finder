"""Branded ID types and the small shared aliases of the domain."""

from __future__ import annotations

from typing import Literal, NewType

DocId = NewType("DocId", str)
UnitId = NewType("UnitId", str)  # `p12.4`, `p12.h1`, `p12.t1r3`, `p12.f1`, `p12.f1.2`; never prefixed with the document
FactId = NewType("FactId", str)  # `f_` + 10 hex digits
BidId = NewType("BidId", str)
ConflictId = NewType("ConflictId", str)
RelationId = NewType("RelationId", str)  # `r_` + 10 hex digits
GroupId = NewType("GroupId", str)  # `g_` + 10 hex digits
PairId = NewType("PairId", str)  # `p_` + 10 hex digits

Kind = Literal["sentence", "heading", "table_row", "list_item", "picture", "reading"]  # reading: a line the model read off a picture
Status = Literal["valid", "needs_review", "conflict"]

# JSON as data: what a stored file holds.
Json = str | int | float | bool | None | list["Json"] | dict[str, "Json"]
