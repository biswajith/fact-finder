"""Every ID rule, once (DECISIONS section 4). Each is a short SHA-1 of its parts, so stored IDs and
correction logs written by earlier versions stay valid; tests/foundation/test_ids.py pins the outputs."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from .types import BidId, ConflictId, DocId, FactId, GroupId, PairId, RelationId, UnitId


# What a fact ID looks like in text: `f_` for a fact read from a document (a digest, above), `u_` for one the team added (the ledger's
# `entries.new_id("u_", 10)`), then 10 lowercase hex digits. FACT_ID_LOOSE also takes a mistyped one, so a check can say it is unknown.
FACT_ID = r"[fu]_[0-9a-f]{10}"
FACT_ID_LOOSE = r"[fu]_[0-9A-Za-z]+"


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:10]


def fact_id(doc_id: DocId | str, unit_id: UnitId | str) -> FactId:
    """The fact is the unit: the ID holds no code and no wording."""
    return FactId("f_" + _digest(f"{doc_id}|{unit_id}"))


def contradiction_id(doc_id: DocId | str, unit_ids: Iterable[UnitId | str]) -> FactId:
    """A contradiction (Q) fact is the set of units it cites."""
    return FactId("f_" + _digest(f"{doc_id}|Q|{','.join(sorted(unit_ids))}"))


def relation_id(source: tuple[str, str], kind: str, target: tuple[str, str]) -> RelationId:
    """The same relation always has the same ID, so a rejection stays attached to it.
    `source` and `target` are (document, unit) pairs."""
    return RelationId("r_" + _digest(f"{source[0]}|{source[1]}|{kind}|{target[0]}|{target[1]}"))


def conflict_id(fact_ids: Iterable[FactId | str], reason: str) -> ConflictId:
    """A document conflict: the sorted set of its facts and a reason word."""
    return ConflictId("d:" + _digest("|".join(sorted(set(fact_ids))) + "|" + reason))


def group_id(scope: BidId | DocId | str, kind: str, fact_ids: Iterable[FactId | str]) -> GroupId:
    """A group hashes the bid (or the document it was found in) with its kind and members."""
    return GroupId("g_" + _digest("|".join([scope, kind, *sorted(fact_ids)])))


def prompt_hash(*parts: str) -> str:
    """Which wording of a prompt gave a stored answer: its texts, rendered with fixed stand-in inputs by the module that
    sends it, so the hash changes with every word of the prompt and with nothing of the document or the bid. Recorded
    with the answer; nothing is looked up by it."""
    blob = json.dumps(list(parts), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def pair_id(fact_a: FactId | str, fact_b: FactId | str, reason: str) -> PairId:
    """A pair of facts that may disagree: the two IDs, whichever order, and the reason."""
    return PairId("p_" + _digest("|".join(sorted([fact_a, fact_b])) + "|" + reason))
