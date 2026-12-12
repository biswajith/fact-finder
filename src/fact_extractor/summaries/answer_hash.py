"""The staleness hash of a card's answer.

An answer is stale when what it was written from changed: the facts it cites (directly or through its blocks) as they are
now, the documents read, or the card's prompt. `HashInputs` keeps the three parts apart, so the page can say which one
moved; `digest()` is the one string stored with the answer. Pure: the caller resolves the cited IDs (`chat/card_cites.py`)
and fingerprints the documents.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, strs, sub, text
from ..domain.types import Json

OPEN_CONFLICTS = "open_conflict_ids"  # the key on a fact record that lists the IDs of the open conflicts naming it
MISSING = "missing"  # a cited fact that no longer exists (deleted, or never there): the answer must be written again


def _digest(value: Json) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def fact_digest(f: Rec) -> str:
    """What of a fact an answer can depend on: category, flags, text, status, resolution and the value it states now, its note,
    and the open conflicts it is part of (`OPEN_CONFLICTS`: the caller puts their IDs on the fact, `chat/card_state.facts_by_id`).
    The note and the conflicts join the digest only when there are some, so a fact with neither hashes as it did before they
    were counted and no card that cites only such facts goes stale for it."""
    flags: list[Json] = [*sorted(strs(f, "flags"))]
    parts: list[Json] = [text(f, "category"), flags, text(f, "text"), text(f, "status"), f.get("resolution"),
                         f.get("deleted") is True, f.get("value_now")]
    extra: dict[str, Json] = {}
    if note := text(f, "note"):
        extra["note"] = note
    if open_conflicts := strs(f, OPEN_CONFLICTS):
        extra["open_conflicts"] = [*sorted(open_conflicts)]
    return _digest([*parts, extra] if extra else parts)


@dataclass(frozen=True)
class HashInputs:
    """What an answer was written from: cited fact ID to the digest of that fact, the documents read, the prompt's digest."""

    facts: dict[str, str]
    documents: tuple[str, ...]
    prompt: str

    def digest(self) -> str:
        return _digest([dict(sorted(self.facts.items())), [*self.documents], self.prompt])

    def to_json(self) -> Rec:
        return {"facts": dict(sorted(self.facts.items())), "documents": [*self.documents], "prompt": self.prompt}

    @classmethod
    def from_json(cls, raw: Rec) -> HashInputs:
        facts = sub(raw, "facts")
        return cls({k: v for k, v in facts.items() if isinstance(v, str)}, tuple(strs(raw, "documents")), text(raw, "prompt"))


def inputs_for(cited_ids: Sequence[str], facts: Mapping[str, Rec], *, documents: Sequence[str], prompt: str) -> HashInputs:
    """The inputs of an answer. `facts` holds every fact as it is now, by ID; `documents` are strings that change when a
    document read for the bid changes (an ID with its fingerprint); an ID not in `facts` counts as missing."""
    found = {i: fact_digest(facts[i]) if i in facts else MISSING for i in cited_ids}
    return HashInputs(found, tuple(sorted(set(documents))), _digest(prompt))


def why_stale(stored: HashInputs, now: HashInputs) -> list[str]:
    """What moved since the answer was written, in words for the page: empty when nothing did."""
    out: list[str] = []
    changed = sorted(i for i in stored.facts if now.facts.get(i) != stored.facts[i])
    if changed:
        out.append(f"{len(changed)} cited fact{'s' if len(changed) != 1 else ''} changed: {', '.join(changed[:5])}"
                   + (" and more" if len(changed) > 5 else ""))
    if stored.documents != now.documents:
        out.append("the documents read changed")
    if stored.prompt != now.prompt:
        out.append("the card's prompt changed")
    return out
