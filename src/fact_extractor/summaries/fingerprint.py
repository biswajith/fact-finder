"""What a section was written from, and the fingerprint that says it changed.

The fingerprint hashes every fact the section is written from (ID, category, flags, text, resolution) and the customer's
decisions, so a changed, deleted or added fact, a decision on a conflict or a value the team set makes the section stale.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from ..domain.records import Rec, strs, sub, text
from ..domain.types import Json
from ..ledger import State


def _on_questions(state: State, ids: set[str]) -> tuple[list[str], set[str]]:
    """The choices the extraction's conflicts got (kept on the Q fact), and the IDs of those conflicts."""
    out: list[str] = []
    done: set[str] = set()
    for q in state.visible():
        resolution = q.get("resolution")
        if not isinstance(resolution, dict):
            continue
        c = state.conflict(text(resolution, "conflict_id"))
        if c is not None and ids & set(strs(c, "fact_ids")):
            out.append(f"{text(q, 'text')} -> {text(resolution, 'text')}")
            done.add(text(c, "id"))
    return out, done


def _on_conflicts(state: State, ids: set[str], done: set[str]) -> list[str]:
    """The choices on the other resolved conflicts (the ones the chat agent raised keep theirs on the conflict)."""
    out: list[str] = []
    for c in state.conflicts:
        r = sub(c, "resolution")
        if c["status"] != "resolved" or not r or text(c, "id") in done or not ids & set(strs(c, "fact_ids")):
            continue
        choice = (text(r, "text") or text(r, "label")).strip()
        if choice:
            out.append(f"{text(c, 'title')} -> {choice}")
    return out


def decisions(state: State, facts: Sequence[Rec]) -> list[str]:
    """What the customer decided on resolved conflicts that touch a fact of this section. A choice can matter without changing
    any fact, so it is given to the summary as it is. A value the team set in place of what the documents say is told too: the
    facts keep their wording."""
    ids = {text(f, "fact_id") for f in facts}
    out, done = _on_questions(state, ids)
    out += _on_conflicts(state, ids, done)
    keys = {text(f, "key") for f in facts if text(f, "key")}
    for v in state.values:
        if v["status"] == "decided" and text(v, "key") in keys:
            out.append(f"{text(v, 'thing')}, {text(v, 'attribute').lower()} -> {text(v, 'value')}")
    return out


def input_hash(facts: Sequence[Rec], decided: Sequence[str]) -> str:
    """A fingerprint of everything the model is given, so any change to it shows as stale."""
    rows: list[Json] = []
    for f in sorted(facts, key=lambda f: text(f, "fact_id")):  # fact IDs are unique: the order is the IDs'
        flags: list[Json] = [*sorted(strs(f, "flags"))]
        rows.append([text(f, "fact_id"), text(f, "category"), flags, text(f, "text"), f.get("resolution")])
    spoken: list[Json] = [*decided]
    blob: Json = [rows, spoken]
    return hashlib.sha256(json.dumps(blob, sort_keys=True).encode()).hexdigest()[:16]
