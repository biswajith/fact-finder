"""Step 2 of the outline: the structure, the parts of the response in order.

What the model is shown (`structure_input`), the strict checks of its answer (`check_structure`, `check_criteria`; the list of
problems is sent back on the ask-again, nothing is repaired in code), and the readers of an accepted answer (`criteria_answers`,
`groups_of`, `returned_by_part`, `parts_block`).
"""

from __future__ import annotations

import collections
import re
from collections.abc import Mapping, Sequence

from ..domain.records import Rec, items, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .gather import Entry, Gathered, one_line
from .prescribed import PART_KINDS, prescribed_parts


def labels_of(v: Json) -> list[str]:
    """The texts of a list; anything else gives an empty list."""
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _found_lines(found: Rec | None) -> list[str]:
    """What the buyer prescribes, as the find step (or the reading of the documents) gave it."""
    if found is None:
        return ["not found: the step failed"]
    out = [f"prescribed: {found.get('prescribed')}. {one_line(str(found.get('why') or ''))}"]
    if found.get("prescribed") == "no":
        return [*out, "(none)"]
    out.append(f"order or format rule: {one_line(str(found.get('order_rule') or '')) or 'none'}")
    return out + [_prescribed_line(lab, q) for lab, q in prescribed_parts(found)]


def _prescribed_line(lab: str, q: Rec) -> str:
    cite = q.get("cite") or []
    return (f"{lab} | {q.get('title')} | {q.get('kind')} | group: {one_line(str(q.get('group') or '')) or 'none'} | "
            f"the buyer's words: {one_line(str(q.get('contains') or ''))} | answers: {one_line(str(q.get('answers') or '')) or 'none'} | "
            f"from: {', '.join(str(c) for c in cite) if isinstance(cite, (list, str)) else ''}")


def _table_lines(tables: Sequence[Rec]) -> list[str]:
    out: list[str] = []
    for t in tables:
        out.append(f"{t['ref']} | d{t['doc_no']} | p{t['page']} | {t['section']} | {t['rows']} rows")
        rows = t["all_rows"]
        out += [f"  {r}" for r in rows] if isinstance(rows, list) else []
    return out


def structure_input(about: str, gathered: Gathered, found: Rec | None) -> str:
    out = [f"The response to plan: {about}", "", "THE OUTLINE THE BUYER PRESCRIBES (found by reading the buyer's documents)"]
    out += _found_lines(found)
    out += ["", "THE CUSTOMER'S OWN SECTIONS", "none", "", "THE BUYER'S DOCUMENTS"]
    out += [f"{d.no} | {d.label or d.doc_id} | {d.playbook}" for d in gathered.buyer_docs]
    out += ["", "HEADINGS (ref | document | page | title | units under it)"]
    out += [f"{h['ref']} | d{h['doc_no']} | p{h['page']} | {h['title']} | {h['units']}" for h in gathered.headings]
    out += ["", "TABLES, every row in full (a table's header line: ref | document | page | under heading | rows; then one row per line)"]
    out += _table_lines(gathered.tables)
    out += ["", "WHAT THE BUYER SAYS ABOUT SUBMISSION, LAYOUT AND SCORING (fact id | category | text)"]
    out += [f"{f['fact_id']} | {f['category']} | {f['text']}" for f in gathered.layout_facts]
    out += ["", "WHAT HAS TO BE ANSWERED (label | kind | the heading it comes from | text)"]
    out += [item_line(x) for x in gathered.answer_items]
    out += ["", "STATEMENTS ABOUT HOW THE RESPONSE IS EVALUATED (label | text)"]
    out += [f"{x.label} | {x.item.text}" for x in gathered.criteria]
    return "\n".join(out)


def item_line(x: Entry) -> str:
    where = f'under "{x.heading}"' if x.heading else "heading not known"
    return f"{x.label} | {x.item.list} | {where} | {one_line(x.item.text)}"


class _Tally:
    """How step 2 answered each C label: the kinds of answer it was listed under, and the problems found so far."""

    def __init__(self, given: Sequence[str]) -> None:
        self.given = set(given)
        self.problems: list[str] = []
        self.kinds: dict[str, set[str]] = collections.defaultdict(set)

    def listed(self, lab: str, kind: str) -> None:
        if lab not in self.given:
            self.problems.append(f"{lab}: not a criterion label you were given (listed under {kind})")
        self.kinds[lab].add(kind)

    def labels_list(self, v: Json, what: str) -> None:
        """A list of labels, or nothing; a list with anything else in it is a problem."""
        if v is not None and (not isinstance(v, list) or any(not isinstance(x, str) for x in v)):
            self.problems.append(what)


def _criteria_of_parts(s: Rec, tally: _Tally) -> None:
    for p in items(s, "parts"):
        if not isinstance(p, dict):
            continue
        v = p.get("criteria")
        tally.labels_list(v, f"{p.get('key')}: criteria is not a list of labels")
        for lab in labels_of(v):
            tally.listed(lab, "a part's criteria")


def _criteria_whole(s: Rec, tally: _Tally) -> None:
    v = s.get("criteria_whole")
    tally.labels_list(v, "criteria_whole is not a list of labels")
    for lab in labels_of(v):
        tally.listed(lab, "criteria_whole")


def _not_criteria(s: Rec, tally: _Tally) -> None:
    v = s.get("not_criteria")
    if v is not None and not isinstance(v, list):
        tally.problems.append("not_criteria is not a list")
    for e in v if isinstance(v, list) else []:
        label = e.get("label") if isinstance(e, dict) else None
        if not isinstance(e, dict) or not isinstance(label, str):
            tally.problems.append("a not_criteria entry has no label")
            continue
        tally.listed(label, "not_criteria")
        reason = e.get("reason")
        if not (isinstance(reason, str) and reason.strip()):
            tally.problems.append(f"{label}: in not_criteria with no reason")


def check_criteria(s: Rec, c_labels: Sequence[str]) -> list[str]:
    """Strict check of how step 2 answered every C label: in parts' criteria, criteria_whole or not_criteria. Nothing repaired."""
    tally = _Tally(c_labels)
    _criteria_of_parts(s, tally)
    _criteria_whole(s, tally)
    _not_criteria(s, tally)
    for lab in sorted(tally.kinds, key=lambda x: (len(x), x)):
        if len(tally.kinds[lab]) > 1:
            tally.problems.append(f"{lab}: listed under more than one kind of answer ({', '.join(sorted(tally.kinds[lab]))})")
    tally.problems += [f"{lab}: not answered" for lab in c_labels if lab not in tally.kinds]
    return tally.problems


def _answer(places: list[str], status: str = "", reason: str = "") -> Rec:
    return {"places": [*places], "status": status, "reason": reason}


def _answers_in_parts(s: Rec, given: set[str]) -> dict[str, Rec]:
    """The C labels the parts carry, each with the keys of the parts, in the order first seen."""
    in_parts: dict[str, list[str]] = {}
    for p in items(s, "parts"):
        if isinstance(p, dict) and isinstance(p.get("key"), str):
            for lab in labels_of(p.get("criteria")):
                if lab in given and p["key"] not in in_parts.setdefault(lab, []):
                    in_parts[lab].append(str(p["key"]))
    return {lab: _answer(places) for lab, places in in_parts.items()}


def criteria_answers(s: Rec | None, c_labels: Sequence[str]) -> dict[str, Rec]:
    """label -> {"places", "status", "reason"} for the C labels step 2 answered (the same shape as a placement). A label it
    did not answer is absent. Nothing is repaired: check_criteria reports a label given under two kinds, and the first kind wins here."""
    given = set(c_labels)
    s = s or {}
    out = _answers_in_parts(s, given)
    for lab in labels_of(s.get("criteria_whole")):
        if lab in given and lab not in out:
            out[lab] = _answer([WHOLE])
    for e in items(s, "not_criteria"):
        if isinstance(e, dict) and e.get("label") in given and e["label"] not in out:
            out[str(e["label"])] = _answer([], "not criteria", str(e.get("reason") or "").strip())
    return out


def _check_parts(parts: list[Json]) -> tuple[list[str], list[Json]]:
    """The key, kind and title of every part: (problems, the keys in order)."""
    problems: list[str] = []
    keys: list[Json] = []
    for i, p in enumerate(parts, 1):
        if not isinstance(p, dict):
            problems.append(f"part {i} is not an object")
            continue
        k = p.get("key")
        if k in keys:
            problems.append(f"key {k} used twice")
        keys.append(k)
        if not (isinstance(k, str) and re.fullmatch(r"S\d+", k)):
            problems.append(f"part {i} has the key {k!r}, not S<n>")
        if p.get("kind") not in PART_KINDS:
            problems.append(f"{k}: kind {p.get('kind')!r} is not one of {PART_KINDS}")
        if not isinstance(p.get("title"), str) or not p.get("title"):
            problems.append(f"{k}: no title")
    return problems, keys


def _check_from(parts: list[Json], plabels: Mapping[str, Rec], used: dict[str, list[Json]]) -> list[str]:
    """Each part's "from": a list of the P labels it comes from; empty only for a proposed part."""
    problems: list[str] = []
    for p in parts:
        if not isinstance(p, dict):
            continue
        f = p.get("from")
        if not isinstance(f, list) or any(not isinstance(x, str) for x in f):
            problems.append(f"{p.get('key')}: from {f!r} is not a list of P labels")
            continue
        if not f and plabels and not p.get("proposed"):
            problems.append(f"{p.get('key')}: from is empty but the part is not marked proposed")
        for x in f:
            if x not in plabels:
                problems.append(f"{p.get('key')}: from {x!r} is not a P label you were given")
            else:
                used[str(x)].append(p.get("key"))
    return problems


def _check_not_parts(s: Rec, plabels: Mapping[str, Rec], used: dict[str, list[Json]]) -> list[str]:
    problems: list[str] = []
    not_parts = s.get("not_parts", [])
    if not isinstance(not_parts, list):
        return ["not_parts is not a list"]
    for q in not_parts:
        lab = q.get("label") if isinstance(q, dict) else None
        reason = q.get("reason") if isinstance(q, dict) else None
        if lab not in plabels:
            problems.append(f"not_parts: {lab!r} is not a P label you were given")
        elif not isinstance(reason, str) or not reason.strip():
            problems.append(f"not_parts: {lab} has no reason")
        else:
            used[str(lab)].append("not_parts")
    return problems


def _check_returned_parts(lab: Json, ps: Json, keys: Sequence[Json]) -> list[str]:
    if not isinstance(ps, list) or not ps or any(not isinstance(x, str) for x in ps):
        return [f"returned_as {lab}: \"parts\" must be a non-empty list of part keys, for example [\"S1\"]"]
    problems = [f"returned_as {lab}: part {x} does not exist; use only keys of your own parts ({', '.join(str(k) for k in keys)})"
                for x in ps if x not in keys]
    if len(set(str(x) for x in ps)) != len(ps):
        problems.append(f"returned_as {lab}: a part is named twice in \"parts\"; name each part once")
    return problems


def _check_returned_entry(n: int, q: Json, *, plabels: Mapping[str, Rec], keys: Sequence[Json],
                          used: dict[str, list[Json]]) -> list[str]:
    if not isinstance(q, dict):
        return [f"returned_as entry {n} is not an object: send {{\"label\", \"name\", \"parts\", \"why\"}}"]
    problems: list[str] = []
    lab = q.get("label")
    if lab not in plabels:
        problems.append(f"returned_as entry {n}: label {lab!r} is not a P label you were given; use one of {', '.join(plabels) or 'none'}")
    else:
        used[str(lab)].append("returned_as")
    name, why = q.get("name"), q.get("why")
    if not isinstance(name, str) or not name.strip():
        problems.append(f"returned_as {lab}: \"name\" is empty; send the buyer's name for the form, template or file")
    if not isinstance(why, str) or not why.strip():
        problems.append(f"returned_as {lab}: \"why\" is empty; send the buyer's words that say these parts are answered in it")
    return problems + _check_returned_parts(lab, q.get("parts"), keys)


def _check_returned(s: Rec, plabels: Mapping[str, Rec], *, keys: Sequence[Json], used: dict[str, list[Json]]) -> list[str]:
    returned = s.get("returned_as", [])
    if not isinstance(returned, list):
        return ['returned_as is not a list: send a list, empty when there is none']
    problems: list[str] = []
    for n, q in enumerate(returned, 1):
        problems += _check_returned_entry(n, q, plabels=plabels, keys=keys, used=used)
    return problems


def _check_used(plabels: Mapping[str, Rec], used: Mapping[str, list[Json]], found: Rec | None) -> list[str]:
    """A P label answered more than once; with a prescribed outline, a P label not answered at all."""
    problems = [f"{lab} is answered more than once ({', '.join(str(k) for k in ks)})" for lab, ks in used.items() if len(ks) > 1]
    if isinstance(found, dict) and found.get("prescribed") in ("yes", "partly"):
        problems += [f'{lab} "{q.get("title")}": no part comes from it and it is in neither returned_as nor not_parts'
                     for lab, q in plabels.items() if lab not in used]
    return problems


def _check_group_key(gk: Json, keys: Sequence[Json], gkeys: Sequence[Json]) -> list[str]:
    if not isinstance(gk, str) or not gk:
        return [f"a group has the key {gk!r}"]
    if gk in gkeys:
        return [f"group key {gk} used twice"]
    if gk in keys or gk == WHOLE:
        return [f"group key {gk} is also a part key or a reserved word"]
    return []


def _check_group(g: Json, keys: Sequence[Json], *, gkeys: list[Json], in_group: dict[str, Json]) -> list[str]:
    if not isinstance(g, dict):
        return ["a group is not an object"]
    gk = g.get("key")
    problems = _check_group_key(gk, keys, gkeys)
    gkeys.append(gk)
    if not isinstance(g.get("title"), str) or not g.get("title"):
        problems.append(f"group {gk}: no title")
    for k in labels_of(g.get("parts")):
        if k not in keys:
            problems.append(f"group {gk}: part {k} does not exist")
        elif k in in_group:
            problems.append(f"part {k} is in two groups ({in_group[k]} and {gk})")
        else:
            in_group[k] = gk
    return problems


def _check_groups(s: Rec, keys: Sequence[Json]) -> list[str]:
    groups = s.get("groups", [])
    if not isinstance(groups, list):
        return ["groups is not a list"]
    problems: list[str] = []
    gkeys: list[Json] = []
    in_group: dict[str, Json] = {}
    for g in groups:
        problems += _check_group(g, keys, gkeys=gkeys, in_group=in_group)
    return problems


def check_structure(s: Rec, c_labels: Sequence[str], found: Rec | None = None) -> list[str]:
    """Strict check of the structure answer. Returns the list of problems, in the order the checks run; nothing is repaired."""
    parts = s.get("parts")
    if not isinstance(parts, list) or not parts:
        return ["there is no list of parts"]
    problems, keys = _check_parts(parts)
    plabels = dict(prescribed_parts(found))
    used: dict[str, list[Json]] = collections.defaultdict(list)
    problems += _check_from(parts, plabels, used)
    problems += _check_not_parts(s, plabels, used)
    problems += _check_returned(s, plabels, keys=keys, used=used)
    problems += _check_used(plabels, used, found)
    if s.get("source") not in ("buyer", "customer", "proposed"):
        problems.append(f"source {s.get('source')!r} is not buyer, customer or proposed")
    return problems + _check_groups(s, keys)


def groups_of(structure: Rec | None) -> list[Rec]:
    raw = (structure or {}).get("groups", [])
    return [g for g in raw if isinstance(g, dict) and isinstance(g.get("key"), str)] if isinstance(raw, list) else []


def returned_by_part(structure: Rec | None) -> dict[str, list[str]]:
    """part key -> the names of the files it is returned as, from the structure's accepted "returned_as"."""
    out: dict[str, list[str]] = {}
    ra = (structure or {}).get("returned_as")
    for q in ra if isinstance(ra, list) else []:
        if isinstance(q, dict) and isinstance(q.get("name"), str):
            for k in labels_of(q.get("parts")):
                out.setdefault(k, []).append(str(q["name"]))
    return out


def parts_block(parts: Sequence[Rec], groups: Sequence[Rec] = (), returned: Mapping[str, list[str]] | None = None) -> str:
    returned = returned or {}
    out = [f"{p['key']} | {p['title']} | {p['kind']} | limit: {p.get('limit') or 'none'}"
           + (f" | returned as: {'; '.join(returned[text(p, 'key')])}" if returned.get(text(p, "key")) else "")
           + (f" | the buyer's words: {p['buyer_words']}" if p.get("buyer_words") else "") for p in parts]
    if groups:
        out += ["", "GROUPS OF PARTS (key | title | parts in it)"]
        out += [f"{g['key']} | {g.get('title')} | {', '.join(labels_of(g.get('parts')))}" for g in groups]
    return "\n".join(out)
