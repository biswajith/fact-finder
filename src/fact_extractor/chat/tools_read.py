"""The tools that only read: search, get_fact, get_values, about, list_conflicts, get_summary, facts_not_in_summary."""

from __future__ import annotations

from collections.abc import Sequence

from ..domain import names as N
from ..domain import words
from ..domain.records import Rec, recs, rec_list, strs, text
from ..domain.types import Json
from ..ledger import Ledger, State, document_order
from ..summaries import BY_KEY, SECTIONS, from_picture
from ..text import search_terms
from . import points
from .args import AboutArgs, GetFactArgs, GetSummaryArgs, GetValuesArgs, ListConflictsArgs, SearchArgs
from .ctx import Ctx
from .errors import ToolError
from .points import Documents
from .search import Corpus, Query, documents_of, load_corpus, search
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
    corpus: Corpus = load_corpus(ctx.ledger)
    q = Query(a.query or "", a.section or "", a.label or "", a.category, a.flag, a.status, a.edited, a.limit)
    asked = a.queries if a.queries is not None else [a.query or ""]
    by_query = not (a.section or "").strip() and any(x.strip() for x in asked)
    near = await _near(ctx, corpus, asked) if by_query else None
    out = search(corpus, q, a.queries, sent=ctx.sent, near=near)
    if by_query and near is None:
        out["note"] = " ".join(x for x in (text(out, "note"), "Searched by words only: the search by meaning is not available.") if x)
    return out


async def _near(ctx: Ctx, corpus: Corpus, asked: list[str]) -> list[Near] | None:
    """Each query's facts by meaning; None when the search by meaning cannot run."""
    if ctx.vectors is None:
        return None
    return await ctx.vectors.near(ctx.ledger.bid.paths, corpus.facts, asked)


def fact_full(f: Rec, state: State | None = None, documents: Documents | None = None) -> Rec:
    """A fact in full, without the fields that are empty or at their usual value. With `state`, it also carries its source and
    its point: the rest of its list, the facts linked to it, the open conflicts."""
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
    return out


def _section_of(f: Rec) -> tuple[int, str]:
    """The document and the section of a fact's first citation; the section is "" when it has no citation."""
    cites = recs(f, "citations")
    return points.doc_no(f), text(cites[0], "section") if cites else ""


def section_facts(read: Sequence[Rec], state: State) -> list[Json]:
    """For each section the facts read are cited in, the other facts of that section of that document, in document order:
    a fact that counts or names a list ("the five mandatory requirements") brings the list with it. At most
    MAX_SECTION_FACTS per section, the nearest to the facts read; `more` says how many were left out."""
    ids = {text(f, "fact_id") for f in read}
    out: list[Json] = []
    for doc, title in dict.fromkeys(k for k in map(_section_of, read) if k[1]):
        same = document_order([f for f in state.facts if not f.get("deleted") and _section_of(f) == (doc, title)])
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


async def get_fact_tool(ctx: Ctx, a: GetFactArgs) -> Rec:
    """One fact (`fact_id`), or several in one call (`fact_ids`, up to 20). Each section they are cited in comes with its
    other facts (`same_section`: one section, or a list of them for several)."""
    state, documents = ctx.ledger.state(), documents_of(ctx.ledger)
    if a.fact_ids is None:
        f = state.get(_one_id(a))
        if f is None:
            raise ToolError(f"no fact {a.fact_id}")
        one = fact_full(f, state, documents)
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
            found.append(fact_full(f, state, documents))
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


_WHY = {"open": "disagrees: a person must choose", "outranked": "weaker source", "placeholder": "replaced by a stated date"}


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
        out["earlier_values"] = [e["value"] for e in recs(v, "earlier")]
    return out


def value_view(v: Rec, state: State, documents: Documents, *, full: bool = True) -> Rec:
    """One key's current value. `full` adds where each value comes from."""
    out: Rec = {"key": v["key"], "value": v["value"]}
    if v["status"]:
        out["status"] = v["status"]
    if v["reason"]:
        out["why"] = v["reason"]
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


async def get_values_tool(ctx: Ctx, a: GetValuesArgs) -> Rec:
    """The current values by key: all of them, those matching a query, or only those a person must settle."""
    state, documents = ctx.ledger.state(), documents_of(ctx.ledger)
    rows = state.values
    if a.keys:
        want = {k.strip().lower() for k in a.keys}
        rows = [v for v in rows if v["key"] in want]
    if a.open is True:
        rows = [v for v in rows if v["status"] == "needs_review"]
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
    return {"conflict_id": c["id"], "kind": c["kind"], "title": c["title"], "description": c["description"],
            "fact_ids": c["fact_ids"], "status": c["status"], "resolution": c["resolution"], "options": options}


async def list_conflicts_tool(ctx: Ctx, a: ListConflictsArgs) -> Rec:
    found: list[Json] = [conflict_view(c) for c in ctx.ledger.state().conflicts if not a.status or c["status"] == a.status]
    return {"conflicts": found}


# --- summaries -------------------------------------------------------------------------------------------


def section_keys(wanted: Sequence[str] | None) -> list[str]:
    """The sections named, all when none; an unknown one is an error that lists the real ones."""
    if wanted is None:
        return [s.key for s in SECTIONS]
    bad = [k for k in wanted if k not in BY_KEY]
    if bad:
        raise ToolError(f"unknown section {bad[0]}; sections: {', '.join(BY_KEY)}")
    return list(wanted)


async def get_summary_tool(ctx: Ctx, a: GetSummaryArgs) -> Rec:
    keys = section_keys(None if a.section is None else [a.section])
    shown: list[Json] = []
    for s in ctx.summaries.sections(ctx.ledger):
        if s["key"] in keys:
            rows: list[Json] = [{k: r[k] for k in ("row", "text", "fact_ids")} for r in recs(s, "rows")]
            shown.append({**{k: s[k] for k in ("key", "title", "stale", "updating", "generated_at", "fact_count")}, "rows": rows})
    return {"sections": shown}


async def facts_not_in_summary_tool(ctx: Ctx, a: GetSummaryArgs) -> Rec:
    keys = section_keys(None if a.section is None else [a.section])
    state = ctx.ledger.state()
    out: Rec = {}
    for s in ctx.summaries.sections(ctx.ledger, state):
        if s["key"] in keys:
            left: list[Json] = [points.brief(f) for f in (state.get(i) for i in strs(s, "uncovered")) if f is not None]
            out[text(s, "key")] = {"has_rows": bool(s["rows"]), "facts": left}
    return {"sections": out}
