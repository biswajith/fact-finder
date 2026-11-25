"""Score a run against a reference list by source ID (REVIEW.md, "A fact is a labelled
source unit").

A reference fact is found when the run has a fact citing its main (first) ID, and found
under the right code when that fact has the reference code or one of its alternates.
No text matching and no judge: the same two files always give the same score. Works on
any facts JSON whose records cite unit IDs, so the earlier pipeline's runs score too.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..domain.categories import FLAGS
from ..domain.records import Rec, recs, text
from ..domain.types import Json
from ..playbooks.definitions import PRECEDENCE


@dataclass
class Item:
    """One reference fact: its code, wording, source IDs and flags."""

    category: str
    text: str
    ids: list[str]
    flags: list[str]
    alt: list[str] = field(default_factory=list)  # other codes that also count as the same

    def same_code(self, other: Item) -> bool:
        return other.category == self.category or other.category in self.alt


def _flags_of(note: str) -> list[str]:
    """The flags in a note (flags and sometimes free text, comma separated); the free text is dropped."""
    flags: list[str] = []
    for part in (p.strip().lower() for p in note.split(",")):
        if part in FLAGS and part not in flags:
            flags.append(part)
    return flags


def _item(parts: list[str]) -> Item:
    flags = _flags_of(parts[3] if len(parts) > 3 else "")
    ids = [i.strip().strip("[]") for i in parts[2].split(",") if i.strip()]
    code, *alt = [c.strip() for c in parts[0].upper().split("/") if c.strip()]
    return Item(code, parts[1].strip(), ids, flags, alt)


def read_lines(path: str | Path) -> list[Item]:
    """Read CODE|fact|IDs|flags lines (the extractor's own output format)."""
    found = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            parts = raw.rstrip("\n").split("|")
            if len(parts) >= 3 and parts[0].strip().upper() not in ("END", "NONE", ""):
                found.append(_item(parts))
    return found


def codes_by_id(records: Sequence[Rec]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if text(r, "category") == "Q":
            continue
        for c in recs(r, "citations"):
            out[text(c, "id")].add(text(r, "category"))
            if text(r, "also"):
                out[text(c, "id")].add(text(r, "also"))
    return out


def _first_code(got: set[str]) -> str:
    return min(got, key=lambda c: PRECEDENCE.index(c) if c in PRECEDENCE else len(PRECEDENCE))


def _found(g: Item, codes: dict[str, set[str]], q_ids: set[str]) -> set[str]:
    """The codes the run filed the reference fact under; a contradiction is found when a Q fact cites either side of it."""
    if g.category == "Q":
        return {"Q"} if set(g.ids) & q_ids else set()
    return codes.get(g.ids[0], set())


def _rates(by_cat: dict[str, dict[str, float]]) -> Rec:
    total = sum(r["gold"] for r in by_cat.values())
    for r in by_cat.values():
        r["recall"] = round(r["found"] / r["gold"], 3)
        r["recall_same_code"] = round(r["same_code"] / r["gold"], 3)
    found, same = sum(r["found"] for r in by_cat.values()), sum(r["same_code"] for r in by_cat.values())
    return {"gold": int(total), "recall": round(found / total, 3) if total else None,
            "recall_same_code": round(same / total, 3) if total else None}


def score(gold: Sequence[Item], records: Sequence[Rec]) -> Rec:
    codes = codes_by_id(records)
    q_ids = {text(c, "id") for r in records if text(r, "category") == "Q" for c in recs(r, "citations")}
    by_cat: dict[str, dict[str, float]] = {}
    missed: list[Json] = []
    wrong_code: list[Json] = []
    for g in gold:
        if not g.ids:
            continue
        row = by_cat.setdefault(g.category, {"gold": 0, "found": 0, "same_code": 0})
        row["gold"] += 1
        got = _found(g, codes, q_ids)
        if not got:
            missed.append({"category": g.category, "text": g.text, "id": g.ids[0]})
            continue
        row["found"] += 1
        if got & ({g.category} | set(g.alt)):
            row["same_code"] += 1
        else:
            wrong_code.append({"category": g.category, "filed_as": _first_code(got), "text": g.text, "id": g.ids[0]})
    rates = _rates(by_cat)
    by_category: dict[str, Json] = {k: dict(v) for k, v in sorted(by_cat.items())}
    return {**rates, "units_used": len(codes), "by_category": by_category, "missed": missed, "wrong_code": wrong_code}
