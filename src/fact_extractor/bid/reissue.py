"""A reissued full RFP.

A reissue has no list of changes. Code aligns the units of the new version with the units of the previous one by text,
in order, so that repeated text pairs up in sequence. An aligned unit keeps the votes the previous version gave it; every
other unit is labelled by the model, together with any continuation whose coded unit did not align. A fact is carried
over when every one of its units aligns to the units of one old fact; `alignment.json` keeps the old-to-new fact ID map
so the user's corrections follow it.

Comparing two extracted fact lists instead would report false changes: labels differ between runs. No model call is made
here that the normal run does not make, and none for RELATE.
"""

from __future__ import annotations

import copy
import dataclasses
import difflib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, is_q, items, rec_list, strs, sub, text
from ..domain.types import UnitId
from ..domain.units import Tagged
from ..extract import Carry, Job, Result
from ..extract import extract as _extract
from ..extract import facts as _facts
from ..extract.label import CONTINUES, Voted
from ..extract.xref import norm
from ..llm import LLMClient
from ..playbooks import Playbook
from ..store import read_json_or
from .manifest import Bid
from .order import issue_order
from .stored import Stored, stored_of


def _match(old: Tagged, new: Tagged) -> tuple[dict[str, str], list[str], list[str], list[str]]:
    """Equal blocks pair in order. In a block where the old text was replaced, the first units pair as changed; the
    surplus on either side is new or removed."""
    a, b = list(old.anchors.values()), list(new.anchors.values())
    ka = [(x.kind, norm(x.text)) for x in a]
    kb = [(x.kind, norm(x.text)) for x in b]
    pairs: dict[str, str] = {}
    changed: list[str] = []
    added: list[str] = []
    removed: list[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes():
        if tag == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                pairs[b[j].id] = a[i].id
        elif tag == "delete":
            removed += [x.id for x in a[i1:i2]]
        elif tag == "insert":
            added += [x.id for x in b[j1:j2]]
        else:
            both = min(i2 - i1, j2 - j1)
            changed += [x.id for x in b[j1:j1 + both]]
            added += [x.id for x in b[j1 + both:j2]]
            removed += [x.id for x in a[i1 + both:i2]]
    return pairs, changed, added, removed


def _old_voted(rows: Sequence[Rec]) -> dict[str, Voted]:
    out: dict[str, Voted] = {}
    for r in rows:
        also = r.get("also")
        out[text(r, "id")] = Voted(text(r, "label"), also if isinstance(also, str) else None, strs(r, "flags"), strs(r, "votes"),
                                   text(r, "key"), text(r, "value"), strs(r, "key_votes"), strs(r, "mentions"))
    return out


def _copy(v: Voted) -> Voted:
    return Voted(v.label, v.also, list(v.flags), list(v.votes), v.key, v.value, list(v.key_votes), list(v.mentions))


@dataclass(frozen=True)
class _Aligned:
    """What a reissue keeps of the previous version: units that aligned, with the votes and statements they carry."""

    pairs: dict[str, str]
    changed: list[str]
    added: list[str]
    removed: list[str]
    carried: dict[str, Voted]
    statements: dict[str, str]
    named: dict[str, tuple[str, ...]]  # the units a carried statement uses, as the new version's IDs
    old_groups: list[_facts.Group]
    old_facts: dict[str, Rec]


def _used_now(fact: Rec, inverse: Mapping[str, str]) -> tuple[str, ...]:
    """The units an old fact's statement uses, as the new version's IDs; none when one of them has no counterpart,
    so the figure check refuses the carried statement."""
    used = [text(x, "id") for x in rec_list(fact.get("uses"))]
    return tuple(inverse[x] for x in used) if all(x in inverse for x in used) else ()


def _carry(new: Tagged, old: Tagged, rows: Sequence[Rec], *, before: Stored, pb: Playbook) -> _Aligned:
    pairs, changed, added, removed = _match(old, new)
    inverse = {o: n for n, o in pairs.items()}
    old_voted = _old_voted(rows)
    old_groups = _facts.group(old_voted, [u for u in old.anchors if u in old_voted], pb)
    old_main = {i: g.main for g in old_groups for i in g.ids}
    order = {u: n for n, u in enumerate(new.anchors)}
    old_facts = {text(f, "fact_id"): f for f in before.facts()}
    carried: dict[str, Voted] = {}
    statements: dict[str, str] = {}
    named: dict[str, tuple[str, ...]] = {}
    for u in new.anchors:
        o = pairs.get(u)
        if o is None or o not in old_voted:
            continue
        v = old_voted[o]
        if v.label == CONTINUES:
            m = inverse.get(old_main.get(o, ""))  # the new unit its coded unit aligned to
            if m is None or order[UnitId(m)] >= order[UnitId(u)]:
                continue  # its coded unit did not align: label it again
        elif v.label in pb.codes:
            f = old_facts.get(_facts.fact_id(before.doc_id, o))
            if f is not None and f.get("text_from") == "model":
                statements[u] = text(f, "text")
                named.update({u: ids} if (ids := _used_now(f, inverse)) else {})
        carried[u] = _copy(v)
    return _Aligned(pairs, changed, added, removed, carried, statements, named, old_groups, old_facts)


def _fact_map(result: Result, al: _Aligned, old_doc_id: str, *, new_doc: Tagged) -> dict[str, str]:
    """Old fact ID -> new fact ID for every fact whose units all aligned to the units of one old fact; the carried
    fact keeps the old wording and the units that wording used. When one of those units has no counterpart in the
    new version, the wording no longer stands: the fact shows the source's words."""
    inverse = {o: n for n, o in al.pairs.items()}
    by_main = {g.main: g for g in al.old_groups}
    fact_map: dict[str, str] = {}
    for f in result.facts:
        cites = rec_list(f.get("citations"))
        if is_q(f) or not cites:
            continue
        cited = [text(c, "id") for c in cites]
        olds = [al.pairs.get(i) for i in cited]
        g = by_main.get(olds[0] or "")
        if g is None or olds != g.ids or cited[0] not in al.carried:
            continue
        before = al.old_facts.get(_facts.fact_id(old_doc_id, g.main))
        if before is None:
            continue
        fact_map[text(before, "fact_id")] = text(f, "fact_id")
        f["text"], f["text_from"] = before["text"], before.get("text_from", f["text_from"])
        f.pop("uses", None)
        used = [text(u, "id") for u in rec_list(before.get("uses"))]
        if used and not all(u in inverse for u in used):
            f["text"], f["text_from"] = f["source_text"], "rfp"
        elif used:
            f["uses"] = [_facts.citation(new_doc.doc_id, new_doc.anchors[UnitId(inverse[u])]) for u in used]
    return fact_map


async def extract(new_doc: Tagged, before: Stored, pb: Playbook, *, client: LLMClient, job: Job) -> Result:
    """Extract `new_doc`, the reissue of the document stored as `before`. Units that align to an old unit keep its
    votes; the rest are labelled and stated in the usual batches. The result's `alignment` is the content of
    `alignment.json`. A stored result with no `labels.json` or `units.json` gives nothing to carry: the document is then
    extracted as a whole."""
    old = before.tagged()
    rows = before.labels()
    if old is None or not rows:
        return await _extract(new_doc, pb, client, job=job)
    al = _carry(new_doc, old, rows, before=before, pb=pb)
    only = [u for u in new_doc.anchors if u not in al.carried]
    result = await _extract(new_doc, pb, client, job=dataclasses.replace(job, carry=Carry(only, al.carried, al.statements, al.named)))
    fact_map = _fact_map(result, al, before.doc_id, new_doc=new_doc)
    alignment: Rec = {"previous": before.doc_id, "units": dict(al.pairs), "facts": dict(fact_map), "changed": [*al.changed],
                      "new": [*al.added], "removed": [*al.removed]}
    result.alignment = alignment
    if al.carried:
        result.carried_prompts = carried_prompts(before, result.prompts)
    result.report["reissue"] = {
        "previous": before.doc_id, "aligned": len(al.pairs), "relabelled": len(only), "carried_facts": len(fact_map),
        "changed": len(al.changed), "new": len(al.added), "removed": len(al.removed)}
    return result


def carried_prompts(before: Stored, kinds: Mapping[str, str]) -> dict[str, list[str]]:
    """For each kind of call, the wordings the votes a reissue keeps came from: the previous result's own, and those it
    had carried itself (a reissue of a reissue). `unknown` for a previous result stored before wordings were recorded."""
    meta = read_json_or(before.paths.meta, {})
    own = sub(meta, "prompts") if isinstance(meta, dict) else {}
    earlier = sub(meta, "carried_prompts") if isinstance(meta, dict) else {}
    out: dict[str, list[str]] = {}
    for kind in kinds:
        found = [*strs(earlier, kind), *([text(own, kind)] if text(own, kind) else [])]
        out[kind] = sorted(set(found)) or ["unknown"]
    return out


def merge_maps(maps: Sequence[Mapping[str, str]]) -> dict[str, str]:
    """One old-to-new fact ID map from the maps of the reissues in issue order, chained: a fact carried A to B and then
    B to C maps A to C (and B to C)."""
    out: dict[str, str] = {}
    for m in maps:
        for k, v in out.items():
            if v in m:
                out[k] = m[v]
        for k, v in m.items():
            out.setdefault(k, v)
    return out


def alignment_maps(bid: Bid) -> list[dict[str, str]]:
    """The old-to-new fact maps of the bid's reissued documents, in issue order."""
    maps = []
    for d in issue_order(bid.manifest()):
        stored = stored_of(bid.layout, d) if d.playbook == "reissued-rfp" else None
        facts = sub(stored.alignment(), "facts") if stored else {}
        if facts:
            maps.append({k: v for k, v in facts.items() if isinstance(v, str)})
    return maps


def bid_map(bid: Bid) -> dict[str, str]:
    """The merged old-to-new fact ID map of a bid, from the `alignment.json` of its reissued documents in issue order.
    Empty for a bid with no reissue."""
    return merge_maps(alignment_maps(bid))


def map_entry(entry: Rec, ids: Mapping[str, str]) -> Rec:
    """The log entry with every fact ID it holds sent through `ids`: its `fact_id`, the `fact_ids` of a `raise` entry's
    fields and the `fact_id` of each change of each option. The entry given is not changed."""
    e = copy.deepcopy(entry)
    fid = e.get("fact_id")
    if isinstance(fid, str) and fid in ids:
        e["fact_id"] = ids[fid]
    fields = e.get("fields")
    if isinstance(fields, dict):
        if isinstance(fields.get("fact_ids"), list):
            fields["fact_ids"] = [ids.get(i, i) if isinstance(i, str) else i for i in items(fields, "fact_ids")]
        for o in rec_list(fields.get("options")):
            for c in rec_list(o.get("changes")):
                cid = c.get("fact_id")
                if isinstance(cid, str) and cid in ids:
                    c["fact_id"] = ids[cid]
    return e


def map_log(log: list[Rec], ids: Mapping[str, str]) -> list[Rec]:
    """`map_entry` for each entry; entries that name no mapped fact are passed on as they are."""
    return [map_entry(e, ids) for e in log] if ids else log


__all__ = ["alignment_maps", "bid_map", "carried_prompts", "extract", "map_entry", "map_log", "merge_maps"]
