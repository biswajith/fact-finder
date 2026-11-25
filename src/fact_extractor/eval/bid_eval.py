"""Score a bid against a key a person wrote by hand. No model call: it reads what the bid stored.

The key is a JSON file with any of three parts:

    {"relations": [{"from": {"doc": "ADD1", "unit": "p1.2"}, "kind": "REPLACES",
                    "to": [{"doc": "RFP", "unit": "p1.2"}]}],
     "sides": {"Dana Pike": "buyer", "Tom Okafor": "ours"},
     "groups": [["restated rule in the RFP", {"doc": "ADD1", "text": "restated rule"}]]}

`doc` is a document ID of the bid (or its number). A relation with no targets (ADDS, NONE) is scored
on its kind alone. A group lists, for each member, a piece of the fact's text (case ignored) or an
object with the `doc` it must come from. A part the key leaves out is not scored.

Scored:
- relations: of the key's relations, how many RELATE gave the same kind and the same targets, how
  many it gave another kind, other targets, or no answer; and how many answers outside the key it
  gave a kind that does something (anything but NONE and ADDS).
- applied: for each key target of a REPLACES or REMOVES, whether the fact it reaches (a heading
  reaches every fact up to the next heading) is flagged replaced; and which facts the bid replaced
  by a relation that the key does not name.
- groups: key groups the bid made, key groups it missed, and "same" groups it made that the key does
  not list (a wrong "same" hides a change, so every restated point has to be in the key).
- sides: confirmed sides of the speakers that match the key, and how many were proposed right.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from ..bid import ladder
from ..bid.manifest import Bid, Manifest
from ..bid.stored import stored_of
from ..domain.records import Rec, items, rec_list, recs, strs, sub, text
from ..domain.types import Json

CHANGES = ("REPLACES", "REMOVES")


def _read_facts(path: Path) -> list[Rec] | None:
    try:
        return rec_list(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def _doc_id(ref: Json, manifest: Manifest) -> str:
    """A key's document: an ID of the bid, or its number."""
    for d in manifest.documents:
        if ref in (d.doc_id, d.no) or str(ref) == str(d.no):
            return d.doc_id
    raise ValueError(f"the key names a document the bid does not have: {ref!r}")


def _targets(row: Rec, manifest: Manifest) -> set[tuple[str, str]]:
    return {(_doc_id(t.get("doc"), manifest), text(t, "unit")) for t in recs(row, "to")}


def _why(got: Rec, row: Rec, have: set[tuple[str, str]], *, want: set[tuple[str, str]]) -> tuple[str, str] | None:
    """(the count a stored answer goes in, why) when it is not the key's; None when it is the same."""
    if not got.get("kind"):
        return "missing", "no answer"
    if got["kind"] != text(row, "kind").upper():
        return "wrong_kind", f"kind {got['kind']}"
    if have != want:
        return "wrong_targets", "targets " + ", ".join(sorted(f"{d}:{u}" for d, u in have)) if have else "no targets"
    return None


def score_relations(bid: Bid, key: Sequence[Rec], manifest: Manifest) -> Rec:
    stored = {d.doc_id: {text(r, "unit"): r for r in rec_list(s.relations().get("units"))}
              for d in manifest.documents if (s := stored_of(bid.layout, d)) is not None}
    expected: set[tuple[str, str]] = set()
    counts = {"right": 0, "wrong_kind": 0, "wrong_targets": 0, "missing": 0, "extra": 0}
    misses: list[Json] = []
    for row in key:
        doc, unit = _doc_id(sub(row, "from").get("doc"), manifest), text(sub(row, "from"), "unit")
        expected.add((doc, unit))
        got = stored.get(doc, {}).get(unit, {})
        have = {(text(t, "doc_id"), text(t, "unit")) for t in recs(got, "targets")}
        miss = _why(got, row, have, want=_targets(row, manifest))
        if miss is None:
            counts["right"] += 1
            continue
        counts[miss[0]] += 1
        misses.append(f"{doc}:{unit} {text(row, 'kind').upper()}: {miss[1]}")
    for doc, rows in stored.items():
        counts["extra"] += sum(1 for u, r in rows.items() if (doc, u) not in expected and text(r, "kind") not in ("", "NONE", "ADDS"))
    return {"expected": len(key), **counts, "misses": misses}


def _units_of(bid: Bid, manifest: Manifest) -> dict[str, list[Rec]]:
    return {d.doc_id: [{"id": text(u, "id"), "kind": text(u, "kind"), "side": text(u, "side"), "text": text(u, "text")}
                       for u in s.unit_rows()]
            for d in manifest.documents if (s := stored_of(bid.layout, d)) is not None}


def _wanted(key: Sequence[Rec], manifest: Manifest, ix: ladder.Index) -> set[str]:
    """The facts the key says a REPLACES or REMOVES reaches (a heading reaches every fact up to the next heading)."""
    want: set[str] = set()
    for row in key:
        if text(row, "kind").upper() not in CHANGES:
            continue
        for doc, unit in _targets(row, manifest):
            if ix.kind_of(doc, unit) == "heading":
                sec = ix.section(doc, unit)
                reached = ix.facts_in(doc, sec[1]) if sec else []
            else:
                reached = ix.by_unit.get((doc, unit), [])[:1]
            want |= {text(f, "fact_id") for f in reached}
    return want


def _replaced_by_relation(facts: Sequence[Rec]) -> set[str]:
    return {
        text(f, "fact_id") for f in facts
        if "replaced" in items(f, "flags")
        and any(text(r, "kind") in (*CHANGES, "DISAGREES") and sub(r, "to").get("fact_id") == f["fact_id"] for r in recs(f, "relations"))
    }


def score_applied(bid: Bid, key: Sequence[Rec], manifest: Manifest, *, facts: Sequence[Rec]) -> Rec:
    """Which facts the key says a REPLACES or REMOVES reaches, against the facts the bid replaced."""
    by_doc: dict[str, list[Rec]] = {}
    for f in facts:
        by_doc.setdefault(text(f, "doc_id"), []).append(f)
    ix = ladder.Index(manifest.documents, by_doc, _units_of(bid, manifest))  # the same reading of a heading as the ladder's
    want, by_relation = _wanted(key, manifest, ix), _replaced_by_relation(facts)
    return {"expected": len(want), "replaced": len(want & by_relation), "not_replaced": len(want - by_relation),
            "replaced_but_not_in_key": len(by_relation - want)}


def _matches(fragment: Json, facts: Sequence[Rec], manifest: Manifest) -> set[str]:
    if isinstance(fragment, str):
        needle, doc = fragment, None
    else:
        frag = fragment if isinstance(fragment, dict) else {}
        needle, doc = text(frag, "text"), _doc_id(frag.get("doc"), manifest)
    return {text(f, "fact_id") for f in facts if needle.casefold() in text(f, "text").casefold() and doc in (None, f.get("doc_id"))}


def _same_groups(facts: Sequence[Rec]) -> dict[str, set[str]]:
    same: dict[str, set[str]] = {}
    for f in facts:
        if text(f, "group_id") and text(f, "group_kind") == "same":
            same.setdefault(text(f, "group_id"), set()).add(text(f, "fact_id"))
    return same


def _label(fragment: Json) -> str:
    return fragment if isinstance(fragment, str) else text(fragment if isinstance(fragment, dict) else {}, "text")


def score_groups(key: Sequence[Json], manifest: Manifest, facts: Sequence[Rec]) -> Rec:
    same = _same_groups(facts)
    found: set[str] = set()
    missed: list[Json] = []
    for fragments in key:
        parts_in = fragments if isinstance(fragments, list) else []
        parts = [_matches(x, facts, manifest) for x in parts_in]
        hit = next((gid for gid, members in same.items()
                    if all(p & members for p in parts) and members <= set().union(*parts)), None)
        if hit:
            found.add(hit)
        else:
            missed.append(" + ".join(_label(x) for x in parts_in))
    return {"expected": len(key), "found": len(found), "missed": len(missed), "wrong": len(set(same) - found), "misses": missed}


def score_sides(key: Rec, manifest: Manifest) -> Rec:
    speakers = [s for d in manifest.documents for s in d.speakers if s.name in key]
    names = {s.name for s in speakers}
    return {
        "expected": len(key), "right": sum(s.side == key[s.name] for s in speakers),
        "wrong": sum(s.side != key[s.name] for s in speakers), "not_in_bid": len(set(key) - names),
        "proposed_right": sum(s.proposed == key[s.name] for s in speakers),
    }


def score(bid: Bid, key: Rec) -> Rec:
    """The counts for each part of the key. Raises FileNotFoundError when the bid has no fact list yet."""
    manifest = bid.manifest()
    facts = _read_facts(bid.paths.facts)
    if facts is None:
        raise FileNotFoundError(f"the bid {bid.bid_id!r} has no fact list: run it first")
    out: Rec = {}
    if "relations" in key:
        rows = rec_list(key["relations"])
        out["relations"] = score_relations(bid, rows, manifest)
        out["applied"] = score_applied(bid, rows, manifest, facts=facts)
    if "groups" in key:
        out["groups"] = score_groups(items(key, "groups"), manifest, facts)
    if "sides" in key:
        out["sides"] = score_sides(sub(key, "sides"), manifest)
    return out


def _relations_lines(result: Rec) -> list[str]:
    r, a = sub(result, "relations"), sub(result, "applied")
    lines = [
        f"relations: {r['right']} of {r['expected']} right; {r['wrong_kind']} wrong kind, {r['wrong_targets']} wrong targets, "
        f"{r['missing']} unanswered; {r['extra']} more answered that the key does not list"]
    lines += [f"  {m}" for m in strs(r, "misses")]
    lines.append(f"applied: {a['replaced']} of {a['expected']} facts replaced that should be; {a['not_replaced']} not replaced; "
                 f"{a['replaced_but_not_in_key']} replaced that the key does not name")
    return lines


def _groups_lines(g: Rec) -> list[str]:
    return [f"groups: {g['found']} of {g['expected']} 'same' groups made; {g['missed']} missed; {g['wrong']} made that the key does not list",
            *[f"  missed: {m}" for m in strs(g, "misses")]]


def report(result: Rec) -> str:
    """The counts as plain lines."""
    lines: list[str] = []
    if "relations" in result:
        lines += _relations_lines(result)
    if "groups" in result:
        lines += _groups_lines(sub(result, "groups"))
    if "sides" in result:
        s = sub(result, "sides")
        lines.append(f"sides: {s['right']} of {s['expected']} speakers on the right side; {s['wrong']} wrong, {s['not_in_bid']} not in the bid; "
                     f"{s['proposed_right']} proposed right")
    return "\n".join(lines) or "the key scores nothing: it has no relations, groups or sides"


__all__ = ["score", "report"]
