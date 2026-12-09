"""Step 2 of the outline: the structure, the parts of the response in order.

What the model is shown (`structure_input`), the strict check of its answer (`check_structure`; the list of problems is sent back
on the ask-again, nothing is repaired in code), and the readers of an accepted answer (`groups_of`, `returned_by_part`, `form_rows`,
`parts_block`, the lines every later step is shown of a part).
"""

from __future__ import annotations

import collections
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, items, recs, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .gather import Entry, Gathered, one_line
from .prescribed import FILE_KINDS, PART_KINDS, prescribed_parts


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
    out += ["", "WHAT THE BUYER SAYS ABOUT SUBMISSION AND LAYOUT (fact id | category | text)"]
    out += [f"{f['fact_id']} | {f['category']} | {f['text']}" for f in gathered.layout_facts]
    out += ["", "WHAT HAS TO BE ANSWERED (label | kind | the heading it comes from | text)"]
    out += [item_line(x) for x in gathered.answer_items]
    out += ["", "STATEMENTS ABOUT HOW THE RESPONSE IS EVALUATED (label | text)"]
    out += [f"{x.label} | {x.item.text}" for x in gathered.place_criteria]
    return "\n".join(out)


def item_line(x: Entry) -> str:
    where = f'under "{x.heading}"' if x.heading else "heading not known"
    return f"{x.label} | {x.item.list} | {where} | {one_line(x.item.text)}"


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


FILE_KINDS = ("form", "attachment", "table")  # the kinds of part that must say what they are for
DECISIONS = ("send back", "read only")  # what may be decided for an attachment, appendix, form or table of the buyer's documents
PURPOSE_ASK = "say in one sentence what this {} is for and what kind of requirement is answered in it rather than in the written parts"


def _said(v: Json) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _check_purposes(s: Rec) -> list[str]:
    """A form, attachment or table part, and every returned_as entry, says what it is for; a section may say nothing."""
    problems = [f"{p.get('key')}: purpose is empty; {PURPOSE_ASK.format(p.get('kind'))}"
                for p in recs(s, "parts") if p.get("kind") in FILE_KINDS and not _said(p.get("purpose"))]
    return problems + [f"returned_as {q.get('label')}: purpose is empty; {PURPOSE_ASK.format('file')}"
                       for q in recs(s, "returned_as") if not _said(q.get("purpose"))]


def _check_attachments(s: Rec, keys: Sequence[Json]) -> list[str]:
    """Each attachment of the buyer's documents is sent back or only read, and the part it is sent back as is one of the parts."""
    attachments = s.get("attachments", [])
    if not isinstance(attachments, list):
        return ["attachments is not a list: send a list, empty when there is none"]
    problems: list[str] = []
    for n, e in enumerate(attachments, 1):
        if not isinstance(e, dict):
            problems.append(f"attachments entry {n} is not an object")
            continue
        ref, d, p = e.get("ref"), e.get("decision"), e.get("part", "")
        if d not in DECISIONS:
            problems.append(f'attachments {ref}: decision {d!r} is not "send back" or "read only"')
        if p != "" and p not in keys:
            problems.append(f"attachments {ref}: part {p!r} is not one of your parts ({', '.join(str(k) for k in keys)}); give one of them, or empty")
    return problems


def _named_fields(s: Rec) -> Iterator[tuple[str, Json]]:
    """(where, value) of every text of the answer in which a part may be named."""
    for p in recs(s, "parts"):
        yield from ((f"parts {p.get('key')} {f}", p.get(f)) for f in ("note", "limit", "purpose"))
    for e in recs(s, "attachments"):
        yield from ((f"attachments {e.get('ref')} {f}", e.get(f)) for f in ("what", "reason", "as"))
    for q in recs(s, "returned_as"):
        yield from ((f"returned_as {q.get('label')} {f}", q.get(f)) for f in ("why", "purpose", "name"))
    yield from ((f"not_parts {q.get('label')} reason", q.get("reason")) for q in recs(s, "not_parts"))
    yield "why", s.get("why")


def _check_named_parts(s: Rec, keys: Sequence[Json]) -> list[str]:
    """Every part key named in a note, limit, purpose, reason, name or why is the key of one of the parts made."""
    joined = ", ".join(str(k) for k in keys)
    problems: list[str] = []
    for where, v in _named_fields(s):
        for token in dict.fromkeys(re.findall(r"\bS\d+\b", v) if isinstance(v, str) else []):
            if token not in keys:
                problems.append(f"{where}: names {token}, which is not one of your parts ({joined}); name only parts you made")
    return problems


NUMBERED = re.compile(r"^(?:section\s+)?(\d+(?:\.\d+)*)\.?(?:\s+|$)(.*)$", re.I)  # "4.2.1. Title", "Section 4 title"


def _number_and_words(title: str) -> tuple[str, str]:
    """The section number a title starts with ("" when none) and its remaining words: lower case, letters and digits only."""
    m = NUMBERED.match(title.strip())
    rest = m.group(2) if m else title
    return (m.group(1) if m else ""), " ".join(re.findall(r"[a-z0-9]+", rest.lower()))


def buyer_heading(title: str, headings: Sequence[Rec]) -> Rec | None:
    """The heading of the buyer's documents a part title is: the same words once numbering, punctuation and case are set aside, or a
    numbered reference ("4.2.1 ...", "Section 4 ...") to the number a heading carries."""
    num, words = _number_and_words(title)
    for h in headings:
        hnum, hwords = _number_and_words(text(h, "title"))
        if (num and num == hnum) or (words and words == hwords):
            return h
    return None


def _check_proposed_parts(s: Rec, headings: Sequence[Rec]) -> list[str]:
    """A part the buyer's outline does not give (from is empty) is not a heading of the buyer's documents. A proposed form, attachment
    or table is exempt: an appendix the buyer only names under a heading is a part of its own, titled as that heading."""
    problems: list[str] = []
    for p in recs(s, "parts"):
        h = buyer_heading(text(p, "title"), headings) if p.get("from") == [] and p.get("kind") not in FILE_KINDS else None
        if h:
            problems.append(f'{p.get("key")} "{p.get("title")}": it is a heading of the buyer\'s documents ({h.get("ref")} "{h.get("title")}"), not a '
                            "part of the response: remove this part. Its items are answered in the prescribed part they belong to, where the "
                            "plan step may make it a subsection")
    return problems


def _check_returned_proposed(s: Rec) -> list[str]:
    """A form or template the buyer asks for is a part, so a returned_as entry does not name proposed parts."""
    proposed = [text(p, "key") for p in recs(s, "parts") if p.get("from") == []]
    problems: list[str] = []
    for q in recs(s, "returned_as"):
        named = [k for k in labels_of(q.get("parts")) if k in proposed]
        if named:
            problems.append(f"returned_as {q.get('label')}: names {', '.join(named)}, which are proposed parts. A form or template the buyer asks "
                            "for stays a part (kind form, attachment or table, from its P label) and the requirements it records are answered "
                            "in it: send it as a part of its own, take it out of returned_as, and remove the proposed parts")
    return problems


def _check_buyer_outline(s: Rec, found: Rec | None, headings: Sequence[Rec]) -> list[str]:
    """When the buyer prescribes an outline it is the outline: a new main part is not a heading of their documents and does not
    stand in for a form or template they ask for."""
    if not (isinstance(found, dict) and found.get("prescribed") == "yes"):
        return []
    return _check_proposed_parts(s, headings) + _check_returned_proposed(s)


def check_structure(s: Rec, found: Rec | None = None, headings: Sequence[Rec] = ()) -> list[str]:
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
    problems += _check_groups(s, keys)
    problems += _check_buyer_outline(s, found, headings)
    return problems + _check_purposes(s) + _check_attachments(s, keys) + _check_named_parts(s, keys)


def groups_of(structure: Rec | None) -> list[Rec]:
    raw = (structure or {}).get("groups", [])
    return [g for g in raw if isinstance(g, dict) and isinstance(g.get("key"), str)] if isinstance(raw, list) else []


def returned_by_part(structure: Rec | None) -> dict[str, list[Rec]]:
    """part key -> [{"name", "purpose"}] of the files it is returned as, from the structure's accepted "returned_as"."""
    out: dict[str, list[Rec]] = {}
    for q in recs(structure or {}, "returned_as"):
        if isinstance(q.get("name"), str):
            for k in labels_of(q.get("parts")):
                out.setdefault(k, []).append({"name": q["name"], "purpose": text(q, "purpose")})
    return out


ROWS_SHOWN = 40  # rows of a part's form shown to a step; the rest are counted
ROW_CHARS = 120  # each row is cut at this length


@dataclass(frozen=True)
class FormRows:
    """The rows of the buyer's tables a part is sent back as: the T refs, then every row of them in order."""

    refs: tuple[str, ...]
    rows: tuple[str, ...]


def form_rows(part_tables: Mapping[str, Sequence[str]], tables: Sequence[Rec]) -> dict[str, FormRows]:
    """part key -> its FormRows, from the T refs each part is sent back as (`run.part_tables`) and the tables gathered. A part with
    no refs is absent; a ref with no gathered table is named but adds no row."""
    by_ref = {text(t, "ref"): t for t in tables}
    return {k: FormRows(tuple(refs), tuple(str(r) for ref in refs for r in items(by_ref.get(ref, {}), "all_rows")))
            for k, refs in part_tables.items() if refs}


def rows_lines(r: FormRows, indent: str = "") -> list[str]:
    """Up to ROWS_SHOWN rows, each cut at ROW_CHARS, then how many more there are."""
    out = [f"{indent}{row[:ROW_CHARS]}" for row in r.rows[:ROWS_SHOWN]]
    more = len(r.rows) - ROWS_SHOWN
    return out + ([f"{indent}... and {more} more rows"] if more > 0 else [])


def _returned_text(files: Sequence[Rec]) -> str:
    return "; ".join(text(f, "name") + (f" (for: {text(f, 'purpose')})" if text(f, "purpose") else "") for f in files)


def _part_line(p: Rec, purpose: str, files: Sequence[Rec]) -> str:
    return (f"{p['key']} | {p['title']} | {p['kind']} | limit: {p.get('limit') or 'none'}"
            + (f" | for: {purpose}" if purpose else "")
            + (f" | returned as: {_returned_text(files)}" if files else "")
            + (f" | the buyer's words: {p['buyer_words']}" if p.get("buyer_words") else ""))


def parts_block(parts: Sequence[Rec], groups: Sequence[Rec] = (), returned: Mapping[str, Sequence[Rec]] | None = None, *,
                purposes: Mapping[str, str] | None = None, rows: Mapping[str, FormRows] | None = None) -> str:
    """One line per part (what it is for, what it is returned as and the buyer's words where given), the rows of its form under it,
    then the groups. `purposes` (part key -> purpose) is read in place of each part's own "purpose" when given."""
    returned, rows = returned or {}, rows or {}
    out: list[str] = []
    for p in parts:
        k = text(p, "key")
        out.append(_part_line(p, purposes.get(k, "") if purposes is not None else text(p, "purpose"), returned.get(k, ())))
        if k in rows:
            r = rows[k]
            out += [f"  rows of its form ({', '.join(r.refs)}, {len(r.rows)} rows):", *rows_lines(r, "    ")]
    if groups:
        out += ["", "GROUPS OF PARTS (key | title | parts in it)"]
        out += [f"{g['key']} | {g.get('title')} | {', '.join(labels_of(g.get('parts')))}" for g in groups]
    return "\n".join(out)
