"""Score a run against a reference list by source ID (REVIEW.md, "A fact is a labelled
source unit").

A reference fact is found when the run has a fact citing its main (first) ID, and found
under the right code when that fact has the reference code or one of its alternates.
No text matching and no judge: the same two files always give the same score. Works on
any facts JSON whose records cite unit IDs, so the earlier pipeline's runs score too.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import FLAGS
from .prompts import PRECEDENCE


@dataclass
class Item:
    """One reference fact: its code, wording, source IDs and flags."""

    category: str
    text: str
    ids: list[str]
    flags: list[str]
    alt: list[str] = field(default_factory=list)  # other codes that also count as the same

    def same_code(self, other: "Item") -> bool:
        return other.category == self.category or other.category in self.alt


def _flags_of(note: str) -> list[str]:
    """The flags in a note (flags and sometimes free text, comma separated); the free text is dropped."""
    flags: list[str] = []
    for part in (p.strip().lower() for p in note.split(",")):
        if part in FLAGS and part not in flags:
            flags.append(part)
    return flags


def read_lines(path: str) -> list[Item]:
    """Read CODE|fact|IDs|flags lines (the extractor's own output format)."""
    items = []
    with open(path) as f:
        for raw in f:
            parts = raw.rstrip("\n").split("|")
            if len(parts) < 3 or parts[0].strip().upper() in ("END", "NONE", ""):
                continue
            flags = _flags_of(parts[3] if len(parts) > 3 else "")
            ids = [i.strip().strip("[]") for i in parts[2].split(",") if i.strip()]
            code, *alt = [c.strip() for c in parts[0].upper().split("/") if c.strip()]
            items.append(Item(code, parts[1].strip(), ids, flags, alt))
    return items


def codes_by_id(records: list[dict]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if r["category"] == "Q":
            continue
        for c in r["citations"]:
            out[c["id"]].add(r["category"])
            if r.get("also"):
                out[c["id"]].add(r["also"])
    return out


def score(gold: list[Item], records: list[dict]) -> dict:
    codes = codes_by_id(records)
    q_ids = {c["id"] for r in records if r["category"] == "Q" for c in r["citations"]}
    by_cat: dict[str, dict] = {}
    missed, wrong_code = [], []
    for g in gold:
        if not g.ids:
            continue
        row = by_cat.setdefault(g.category, {"gold": 0, "found": 0, "same_code": 0})
        row["gold"] += 1
        # A contradiction is found when a Q fact cites either side of it.
        got = ({"Q"} if set(g.ids) & q_ids else set()) if g.category == "Q" else codes.get(g.ids[0], set())
        if not got:
            missed.append({"category": g.category, "text": g.text, "id": g.ids[0]})
            continue
        row["found"] += 1
        if got & ({g.category} | set(g.alt)):
            row["same_code"] += 1
        else:
            first = min(got, key=lambda c: PRECEDENCE.index(c) if c in PRECEDENCE else len(PRECEDENCE))
            wrong_code.append({"category": g.category, "filed_as": first, "text": g.text, "id": g.ids[0]})
    total = sum(r["gold"] for r in by_cat.values())
    for r in by_cat.values():
        r["recall"] = round(r["found"] / r["gold"], 3)
        r["recall_same_code"] = round(r["same_code"] / r["gold"], 3)
    return {
        "gold": total,
        "recall": round(sum(r["found"] for r in by_cat.values()) / total, 3) if total else None,
        "recall_same_code": round(sum(r["same_code"] for r in by_cat.values()) / total, 3) if total else None,
        "units_used": len(codes),
        "by_category": dict(sorted(by_cat.items())),
        "missed": missed,
        "wrong_code": wrong_code,
    }
