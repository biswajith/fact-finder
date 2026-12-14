"""The tools that only read: search, get_fact, get_values, about, list_conflicts, get_bid."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence

from ..bid.keys import SEVERAL
from ..domain import names as N
from ..domain.categories import CATEGORIES, FLAGS
from ..domain import words
from ..domain.records import Rec, rec_of, recs, rec_list, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger, State, document_order
from ..matrix import MatrixService
from ..summaries import from_picture
from ..text import search_terms
from . import points
from .args import CONFLICT_ORIGINS, CONFLICT_STATUSES, FACT_STATUSES, AboutArgs, GetBidArgs, GetFactArgs, GetValuesArgs, ListConflictsArgs, SearchArgs
from .bidrecord import bid_record
from .contents import place_parts
from .ctx import Ctx
from .errors import ToolError
from .points import Documents
from .search import Corpus, Query, documents_of, load_corpus, search, section_known
from .vectors import Near

MAX_FACTS_PER_GET = 20
MAX_SECTION_FACTS = 12  # the facts nearest the one read, when its section has more
MAX_NAMES = 80
ABOUT_LIMIT = 40
MAX_VALUES = 40
FULL_VALUES = 12  # with more values than this, a row leaves out where each value comes from
_FACT_FIELDS = ("fact_id", "category", "text", "flags", "note", "status", "problems", "conflicts", "origin", "edited",
                "deleted", "original", "resolution", "corrections", "unresolved_ids")
_EMPTY: tuple[Json, ...] = (None, "", [], {}, False)


async def search_tool(ctx: Ctx, a: SearchArgs) -> Rec:
    """Words, and with an embedder the meaning too (chat/vectors.py): a fact worded otherwise than the query is still found.
    A section is read whole, so it is not searched by meaning."""
    _checked_search(a)
    corpus: Corpus = load_corpus(ctx.ledger, ctx.places)
    q = Query(a.query or "", a.section or "", a.label or "", a.category, a.flag, a.status, a.edited, a.limit)
    asked = a.queries if a.queries is not None else [a.query or ""]
    by_query = not (a.section or "").strip() and any(x.strip() for x in asked)
    near = await _near(ctx, corpus, asked) if by_query else None
    out = search(corpus, q, a.queries, sent=ctx.sent, near=near)
    _note_read(ctx, a.section, out)
    return _noted(out, _notes(out, corpus, a.section or "", words_only=by_query and near is None))


def _note_read(ctx: Ctx, section: str | None, out: Rec) -> None:
    """A search that names a section and found rows in it has read that section whole: propose_plan checks for one."""
    if (section or "").strip() and not _found_nothing(out):
        ctx.sections_read.add((section or "").strip().lower())


def _noted(out: Rec, note: str) -> Rec:
    return {**out, "note": note} if note else out


def _notes(out: Rec, corpus: Corpus, section: str, *, words_only: bool) -> str:
    """The result's own note, and what else a search should say: it ran by words only, or the section it names is not there."""
    return " ".join(x for x in (text(out, "note"), _WORDS_ONLY if words_only else "", _no_such_section(corpus, section, out)) if x)


_WORDS_ONLY = "Searched by words only: the search by meaning is not available."


def _no_such_section(corpus: Corpus, section: str, out: Rec) -> str:
    """Why a search by section found nothing, when no section heading holds the words given."""
    if not section.strip() or section_known(corpus, section) or not _found_nothing(out):
        return ""
    return (f"No section heading contains \"{section.strip()}\". Give part of a heading as a hit's section shows it; "
            "search with a query to see the headings of the facts about a topic.")


def _found_nothing(out: Rec) -> bool:
    results = recs(out, "results")
    return all(r.get("count") == 0 for r in results) if results else out.get("count") == 0


def _one_of(name: str, value: str | None, allowed: Sequence[str]) -> None:
    if value is not None and value not in allowed:
        raise ToolError(f"{name} {value} is not one of: {', '.join(allowed)}")


def _checked_search(a: SearchArgs) -> None:
    """A search says what it looks for, once, and only in the words of its lists; anything else is refused."""
    if a.query is not None and a.queries is not None:
        raise ToolError("give query or queries, not both")
    _one_of("category", a.category, [*CATEGORIES])
    _one_of("flag", a.flag, FLAGS)
    _one_of("status", a.status, FACT_STATUSES)
    asked = a.queries or ([a.query] if a.query else [])
    filtered = (a.label, a.category, a.flag, a.status, a.edited)
    if not (any(x.strip() for x in asked) or (a.section or "").strip() or a.queries == [] or any(v is not None for v in filtered)):
        raise ToolError("give query (or queries), or section, or a filter (label, category, flag, status, edited)")


async def _near(ctx: Ctx, corpus: Corpus, asked: list[str]) -> list[Near] | None:
    """Each query's facts by meaning; None when the search by meaning cannot run."""
    if ctx.vectors is None:
        return None
    return await ctx.vectors.near(ctx.ledger.bid.paths, corpus.facts, asked)


def fact_full(f: Rec, state: State | None = None, documents: Documents | None = None, *,
              parts: Callable[[Rec], Rec] | None = None) -> Rec:
    """A fact in full, without the fields that are empty or at their usual value. With `state`, it also carries its source and
    its point: the rest of its list, the facts linked to it, the open conflicts. `parts` adds where it sits and the other items
    of its list (`chat/contents.py`)."""
    out: Rec = {k: f[k] for k in _FACT_FIELDS if k in f and f[k] not in _EMPTY}
    if out.get("status") == "valid":
        del out["status"]
    # In a bid a unit is cited as d<no>:<unit ID>, so add_fact can find it again.
    cites: list[Json] = []
    for c in recs(f, "citations"):
        cite: Rec = {k: c[k] for k in ("id", "page_label", "section", "text")}
        if c.get("doc_no"):
            cite["id"] = f"d{c['doc_no']}:{c['id']}"
        cites.append(cite)
    out["citations"] = cites
    if from_picture(f):
        out["from_picture"] = True
    if state is not None:
        documents = documents or {}
        source = points.source_label(f, documents)
        if source:
            out["source"] = source
        points.mark_replaced(out, f, {text(x, "fact_id"): x for x in state.facts})
        if f.get("stale"):
            out["stale"] = f["stale"]
        points.add_value(out, f)
        p = points.point(f, {text(x, "fact_id"): x for x in state.facts}, state.conflicts, documents=documents)
        out.update(points.point_parts(p, text(f, "fact_id")))
        if parts is not None:
            out.update(parts(f))
    return out


def section_of(f: Rec) -> tuple[int, str]:
    """The document and the section of a fact's first citation; the section is "" when it has no citation."""
    cites = recs(f, "citations")
    return points.doc_no(f), text(cites[0], "section") if cites else ""


def section_facts(read: Sequence[Rec], state: State) -> list[Json]:
    """For each section the facts read are cited in, the other facts of that section of that document, in document order:
    a fact that counts or names a list ("the five mandatory requirements") brings the list with it. At most
    MAX_SECTION_FACTS per section, the nearest to the facts read; `more` says how many were left out."""
    ids = {text(f, "fact_id") for f in read}
    out: list[Json] = []
    for doc, title in dict.fromkeys(k for k in map(section_of, read) if k[1]):
        same = document_order([f for f in state.facts if not f.get("deleted") and section_of(f) == (doc, title)])
        at = [i for i, f in enumerate(same) if text(f, "fact_id") in ids]
        others = [f for f in same if text(f, "fact_id") not in ids]
        if not others:
            continue
        mid = (at[0] + at[-1]) // 2 if at else 0
        nearest = sorted(range(len(others)), key=lambda i: abs(same.index(others[i]) - mid))[:MAX_SECTION_FACTS]
        items: list[Json] = [{"fact_id": text(f, "fact_id"), "category": text(f, "category"), "text": text(f, "text")}
                             for f in (others[i] for i in sorted(nearest))]
        row: Rec = {"title": title, "items": items}
        if len(others) > MAX_SECTION_FACTS:
            row["more"] = len(others) - MAX_SECTION_FACTS
        out.append(row)
    return out


def _one_id(a: GetFactArgs) -> str:
    if not a.fact_id:
        raise ToolError(f"give fact_id, or fact_ids (up to {MAX_FACTS_PER_GET})")
    return a.fact_id


def _not_both(a: GetFactArgs) -> None:
    if a.fact_id and a.fact_ids is not None:
        raise ToolError("give fact_id or fact_ids, not both")


async def get_fact_tool(ctx: Ctx, a: GetFactArgs) -> Rec:
    """One fact (`fact_id`), or several in one call (`fact_ids`, up to 20). Each section they are cited in comes with its
    other facts (`same_section`: one section, or a list of them for several)."""
    _not_both(a)
    state, documents = ctx.ledger.state(), documents_of(ctx.ledger)
    parts = place_parts(ctx.places, state.visible(), sent=ctx.sent, here=frozenset(a.fact_ids or []))
    if a.fact_ids is None:
        f = state.get(_one_id(a))
        if f is None:
            raise ToolError(f"no fact {a.fact_id}")
        one = fact_full(f, state, documents, parts=parts)
        nearby = section_facts([f], state)
        if nearby:
            one["same_section"] = nearby[0]
        return one
    if not a.fact_ids:
        raise ToolError("fact_ids must be a non-empty list of fact IDs")
    found: list[Json] = []
    missing: list[Json] = []
    for i in dict.fromkeys(a.fact_ids[:MAX_FACTS_PER_GET]):
        f = state.get(i)
        if f is None:
            missing.append(i)
        else:
            found.append(fact_full(f, state, documents, parts=parts))
    out: Rec = {"facts": found}
    nearby = section_facts([f for i in dict.fromkeys(a.fact_ids[:MAX_FACTS_PER_GET]) if (f := state.get(i)) is not None], state)
    if nearby:
        out["same_section"] = nearby
    if missing:
        out["not_found"] = missing
    if len(a.fact_ids) > MAX_FACTS_PER_GET:
        out["note"] = f"Only the first {MAX_FACTS_PER_GET} IDs were read."
    return out


# --- values ---------------------------------------------------------------------------------------------


def _sources(state: State, documents: Documents, ids: Sequence[str]) -> list[Json]:
    out: list[Json] = []
    for i in ids:
        f = state.get(i)
        if f is not None:
            out.append(" ".join(x for x in (f"[{i}]", points.source_label(f, documents) or "") if x))
    return out


_WHY = {"open": "disagrees: a person must choose", "outranked": "weaker source", "placeholder": "replaced by a stated date",
        SEVERAL: "one buyer document gives this key several values, one per thing it names there: listed, not a dispute"}
_SET_BY = {"ui": "the bid team", "chat": "the chat"}


def _others(v: Rec, state: State, *, documents: Documents, full: bool) -> Rec:
    out: Rec = {}
    others = [o for o in recs(v, "other") if o["why"] != "listed"]
    if others:
        rows: list[Json] = []
        for o in others:
            row: Rec = {"value": o["value"], "why": _WHY[str(o["why"])]}
            if full:
                row["sources"] = _sources(state, documents, strs(o, "fact_ids"))
            rows.append(row)
        out["other_values"] = rows
    listed = [o["value"] for o in recs(v, "other") if o["why"] == "listed"]
    if listed:
        out["also_stated"] = listed
    if v["earlier"]:
        out["earlier_values"] = [_earlier(e) for e in recs(v, "earlier")]
    return out


def _earlier(e: Rec) -> Json:
    """A value the key had before: who set it, when and why, and the document that retired it (a team value)."""
    row: Rec = {"value": e["value"], "set_by": _SET_BY.get(text(e, "source"), "the documents")}
    if text(e, "at"):
        row["on"] = text(e, "at")[:10]
    if text(e, "reason"):
        row["why"] = text(e, "reason")
    if text(e, "retired_by"):
        row["retired_by"] = text(e, "retired_by")
    return row


def _review(v: Rec, state: State) -> Rec:
    """The open team conflict a value under review waits on: its ID and title, and the value the document gives."""
    c = state.conflict(text(v, "review"))
    if c is None:
        return {}
    opts = recs(c, "options")
    return {"under_review": {"conflict_id": c["id"], "title": c["title"], "document_value": text(opts[0], "text") if opts else ""}}


NEEDS_REVIEW_NOTE = ("A value with status needs_review is in an open conflict, and the value shown is only the one picked for now. "
                     "When the customer chooses a value, call set_value with kind decision and that value, even when it is the "
                     "value shown: that settles it and closes the conflict.")
UNDER_REVIEW_NOTE = ("A value with status under_review is the bid team's own value, and a document read after the team set it "
                     "gives another (under_review names the conflict and the document's value). The team's value holds until "
                     "someone chooses on that conflict with resolve_conflict: Use the document (Use the documents when they "
                     "give more than one value), Keep ours, or Ask the buyer. "
                     "Setting the team's value again with set_value is the same as Keep ours: it resolves that conflict.")
UNDER_REVIEW_NOTE_RESTRICTED = ("A value with status under_review is the bid team's own value, and a document read after the team set it "
                                "gives another (under_review names the conflict and the document's value). The team's value holds: leave "
                                "it as it is and say so in your closing line.")
SEVERAL_NOTE = ("A value with status several has no single value: one buyer document gives the key several values, one per thing "
                "it names there (each part, lot or item), listed in other_values. It is not a dispute; when the customer asks, "
                "say which value goes with which thing, and ask which thing they mean before setting one.")
_TO_SETTLE = ("needs_review", "under_review")  # `open`: the values a person must settle


def _value_notes(ctx: Ctx) -> dict[str, str]:
    """The note for each status; the one for under_review names `resolve_conflict` only in a turn that offers it (DECISIONS 9.38)."""
    under = UNDER_REVIEW_NOTE if ctx.offered is None or "resolve_conflict" in ctx.offered else UNDER_REVIEW_NOTE_RESTRICTED
    return {"needs_review": NEEDS_REVIEW_NOTE, "under_review": under, "several": SEVERAL_NOTE}


def value_view(v: Rec, state: State, documents: Documents, *, full: bool = True) -> Rec:
    """One key's current value. `full` adds where each value comes from."""
    out: Rec = {"key": v["key"], "value": v["value"]}
    if v["status"]:
        out["status"] = v["status"]
    if v["reason"]:
        out["why"] = v["reason"]
    if v["status"] == "under_review":
        out.update(_review(v, state))
    out.update(_others(v, state, documents=documents, full=full))
    if full:
        out["sources"] = _sources(state, documents, strs(v, "fact_ids"))
        if not v["earlier"]:  # the value is short: the sentences it comes from carry its conditions
            out["stated_as"] = [text(f, "text") for f in (state.get(i) for i in strs(v, "fact_ids")[:3]) if f is not None]
        ids = set(strs(v, "fact_ids")) | {i for o in recs(v, "other") for i in strs(o, "fact_ids")}
        disputes = [c["title"] for c in state.conflicts if c["status"] == "open" and ids & set(strs(c, "fact_ids"))]
        if disputes:
            out["open_conflicts"] = disputes[:4]
    return out


def _by_keys(rows: list[Rec], keys: list[str]) -> list[Rec]:
    """The values with these keys; a key no value has refuses the whole call and is named."""
    want = [k.strip().lower() for k in keys]
    known = {text(v, "key") for v in rows}
    unknown = [k for k in dict.fromkeys(want) if k not in known]
    if unknown:
        which = "no value has the key" if len(unknown) == 1 else "no value has the keys"
        raise ToolError(f"keys: {which} {', '.join(unknown)}; use keys exactly as get_values lists them: query finds keys by words, "
                        "and no argument lists every key")
    return [v for v in rows if v["key"] in set(want)]


async def get_values_tool(ctx: Ctx, a: GetValuesArgs) -> Rec:
    """The current values by key: all of them, those matching a query, or only those a person must settle."""
    state, documents = ctx.ledger.state(), documents_of(ctx.ledger)
    rows = state.values
    if a.keys:
        rows = _by_keys(rows, a.keys)
    if a.open is True:
        rows = [v for v in rows if v["status"] in _TO_SETTLE]
    query = search_terms(a.query or "")
    if query:
        scored = [(len(query & search_terms(f"{text(v, 'key').replace('-', ' ').replace('.', ' ')} {text(v, 'value')}")), v)
                  for v in rows]
        rows = [v for s, v in sorted(scored, key=lambda x: -x[0]) if s > 0]
    shown: list[Json] = [value_view(v, state, documents, full=len(rows) <= FULL_VALUES) for v in rows[:MAX_VALUES]]
    out: Rec = {"values": shown}
    if len(rows) > MAX_VALUES:
        out["more"] = len(rows) - MAX_VALUES
    if not rows:
        out["note"] = "No keyed value matches. A value without a key is in the facts: use search."
    notes = [note for status, note in _value_notes(ctx).items() if any(v["status"] == status for v in rows[:MAX_VALUES])]
    if notes:
        out["note"] = " ".join(notes)
    return out



# --- names ----------------------------------------------------------------------------------------------


def _name_row(n: N.Name) -> Rec:
    row: Rec = {"name": n.name}
    others: list[Json] = [s for s in [x for x in n.spellings if x != n.name][:4]]
    if others:
        row["also_written"] = others
    return row


def _listed_names(facts: Sequence[Rec]) -> Rec:
    listed = N.names(facts)
    shown: list[Json] = [{**_name_row(n), "facts": len(n.fact_ids)} for n in listed[:MAX_NAMES]]
    out: Rec = {"names": shown}
    if len(listed) > MAX_NAMES:
        out["more"] = len(listed) - MAX_NAMES
    if not listed:
        out["note"] = "This bid's facts record no names. Use search."
    return out


def _fact_line(f: Rec, documents: Documents, by_id: dict[str, Rec]) -> Rec:
    """A fact as a row: its brief, the keyed value it states, and its own value."""
    row = points.brief(f, documents, by_id)
    points.add_value(row, f)
    if f.get("value"):
        row["value"] = f["value"]
    return row


def carried_rows(ledger: Ledger, ids: Sequence[str]) -> list[Rec]:
    """The facts `ids` as they stand in the ledger now, in the order given; a deleted fact, or one no longer there, is left out."""
    state = ledger.state()
    by_id = {text(x, "fact_id"): x for x in state.facts}
    documents = documents_of(ledger)
    return [_fact_line(f, documents, by_id) for f in (by_id.get(i) for i in ids) if f is not None and not f.get("deleted")]


def _about_rows(ctx: Ctx, facts: Sequence[Rec], documents: Documents) -> list[Json]:
    """The facts as search rows; one already sent this turn is its ID with `sent_before`."""
    by_id = {text(x, "fact_id"): x for x in ctx.ledger.state().facts}
    out: list[Json] = []
    for f in facts[:ABOUT_LIMIT]:
        fid = text(f, "fact_id")
        if fid in ctx.sent:
            out.append({"fact_id": fid, "sent_before": True})
            continue
        ctx.sent.add(fid)
        out.append(_fact_line(f, documents, by_id))
    return out


async def about_tool(ctx: Ctx, a: AboutArgs) -> Rec:
    """Every fact that names a person, organisation, team, system or workstream, and the facts that state the same keyed
    values; with no name, the names the facts mention."""
    facts = [f for f in ctx.ledger.state().facts if not f.get("deleted")]
    query = (a.name or "").strip()
    if not query:
        return _listed_names(facts)
    found, named, near = N.about(facts, query)
    if not found:
        return {"names": [], "note": "No fact names that. Call about with no name to see the names, or use search."}
    documents = documents_of(ctx.ledger)
    shown: list[Json] = [_name_row(n) for n in found[:6]]
    out: Rec = {"names": shown, "facts": _about_rows(ctx, named, documents), "same_values": _about_rows(ctx, near, documents)}
    left = max(0, len(named) - ABOUT_LIMIT) + max(0, len(near) - ABOUT_LIMIT)
    if left:
        out["more"] = left
    return out


# --- conflicts -------------------------------------------------------------------------------------------


def conflict_view(c: Rec) -> Rec:
    options: list[Json] = [{"index": i, "label": o["label"], "text": o["text"], "changes": o["changes"],
                            "effect": words.option_effect(o)}
                           for i, o in enumerate(rec_list(c["options"]))]
    out: Rec = {"conflict_id": c["id"], "kind": c["kind"], "title": c["title"], "description": c["description"],
                "fact_ids": c["fact_ids"], "status": c["status"], "resolution": c["resolution"], "asked": c.get("asked"),
                "options": options}
    out["origin"] = c["origin"]
    rule = sub(c, "rule")
    if rule:
        out["rule"] = {k: rule[k] for k in ("id", "name", "approver", "no_exceptions") if k in rule}
    return out


async def list_conflicts_tool(ctx: Ctx, a: ListConflictsArgs) -> Rec:
    _one_of("status", a.status, CONFLICT_STATUSES)
    _one_of("origin", a.origin, CONFLICT_ORIGINS)
    found: list[Json] = [conflict_view(c) for c in ctx.ledger.state().conflicts
                         if (not a.status or c["status"] == a.status) and (not a.origin or c["origin"] == a.origin)]
    return {"conflicts": found}


async def get_bid_tool(ctx: Ctx, a: GetBidArgs) -> Rec:
    """The bid's own record (`chat/bidrecord.py`): what it is, its due date and source, its documents and progress."""
    record = bid_record(ctx.ledger, MatrixService(ctx.holder.model), reading=ctx.reading)
    return rec_of(json.loads(json.dumps(record)))
