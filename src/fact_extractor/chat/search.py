"""The chat's search: every source unit with the label the extraction gave it and the fact line written from it, ranked.

The ranking is measured; do not change it without measuring again (`tests/chat/test_search_ranking.py` pins it):

- a term counts once, by the square of how rare it is among the searched rows, so a row with the rare words of the query beats
  one with several common ones (the buyer's name, "requirements"); a term in the fact line itself counts a quarter more;
- the heading of a row's section is searched with it (a section's sentences often do not repeat the topic its heading names),
  and so are the texts the fact cites;
- rows under a quarter of the best score are left out, so weak matches add no tokens;
- one query gives 10 hits, several give 6 each (up to 10 queries), a search that names a section gives that whole section in
  document order (up to 50).

A hit is its whole point (`points.py`): a fact that is one row of a list comes with the other rows, with the facts of other
documents linked to it and with its open conflicts, and what a result sent in full comes back as its ID with `sent_before`.
`Ledger.check` ranks the neighbours of an added or edited fact with the same function (`ranker`).
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, recs, rec_list, strs, sub, text
from ..domain.types import Json
from ..summaries import from_picture
from ..ledger import Ledger, Ranker
from ..ledger.consistency import MAX_RELATED
from ..store import read_json_or
from ..text import search_terms
from . import points
from .contents import Places, facts_by_unit, list_items, where_of
from .errors import ToolError
from .points import Documents, DocInfo

SEARCH_LIMIT = 10  # hits for one query, unless the model asks for more (up to 50)
SECTION_LIMIT = 50  # hits for a search that names a section: every row of it is wanted
MULTI_QUERY_LIMIT = 6  # hits per query when one search call carries several queries
MAX_QUERIES = 10
FUSION_K = 60  # reciprocal rank fusion: the usual constant
MIN_RELATIVE_SCORE = 0.25  # with a query, rows scoring under this share of the best row are left out
UNIT_TEXT_CHARS = 400
FACT_TEXT_BOOST = 0.25

Hit = tuple[Rec | None, Rec | None]  # (the labelled source unit, the fact coded from it); either may be missing
Scored = tuple[float, int, int, Rec | None, Rec | None]


@dataclass(frozen=True)
class Query:
    """What one search asks for. A filter that is None is not applied."""

    query: str = ""
    section: str = ""
    label: str = ""
    category: str | None = None
    flag: str | None = None
    status: str | None = None
    edited: bool | None = None
    limit: int | None = None
    exclude: str = ""  # a fact left out of the rows (the one whose neighbours are wanted)
    near: Mapping[str, int] | None = None  # fact ID -> rank by meaning (chat/vectors.py); None: words only


@dataclass(frozen=True)
class Corpus:
    """What a search runs over: the bid's labelled units and effective facts as they are now."""

    everything: list[Rec]  # every fact, deleted ones too
    facts: list[Rec]  # the visible facts
    conflicts: list[Rec]
    labels: dict[str, Rec]  # the labelling pass by unit ID, in document order
    documents: Documents
    places: Places = Places()  # where the list items and table rows of the bid are (built once a turn)


def documents_of(ledger: Ledger) -> Documents:
    """The documents of the bid by number; none when the bid has no manifest."""
    try:
        docs = ledger.bid.manifest().documents
    except (OSError, ValueError):
        return {}
    return {d.no: DocInfo(d.file_name, d.playbook) for d in docs}


def load_corpus(ledger: Ledger, places: Places = Places()) -> Corpus:
    state = ledger.state()
    rows = read_json_or(ledger.bid.paths.build / "labels.json", [])
    labels = {text(r, "id"): r for r in rec_list(rows) if "id" in r}
    return Corpus(state.facts, state.visible(), state.conflicts, labels, documents_of(ledger), places)


def limit_of(asked: int | None, default: int, top: int = 50) -> int:
    return max(1, min(top, asked)) if asked is not None else default


def section_of(u: Rec | None, f: Rec | None) -> str:
    if u and u.get("section"):
        return str(u["section"])
    cites = recs(f, "citations") if f else []
    return text(cites[0], "section") if cites else ""


def fact_row(u: Rec | None, f: Rec, documents: Documents, *, by_id: Mapping[str, Rec] | None = None) -> Rec:
    cites = recs(f, "citations")
    row: Rec = {"fact_id": f["fact_id"], "category": f["category"], "text": f["text"],
                "page": cites[0]["page_label"] if cites else (u or {}).get("page")}
    if section_of(u, f):
        row["section"] = section_of(u, f)
    if f["flags"]:
        row["flags"] = f["flags"]
    if f["status"] != "valid":
        row["status"] = f["status"]
    if f["edited"]:
        row["edited"] = True
    source = points.source_label(f, documents)
    if source:
        row["source"] = source
    points.mark_replaced(row, f, by_id)
    if f.get("stale"):
        row["stale"] = f["stale"]
    if from_picture(f):
        row["from_picture"] = True
    points.add_value(row, f)
    return row


def unit_row(u: Rec) -> Rec:
    body = text(u, "text")
    row: Rec = {"unit_id": u["id"], "label": u.get("label"), "page": u.get("page")}
    if section_of(u, None):
        row["section"] = section_of(u, None)
    row["unit_text"] = body if len(body) <= UNIT_TEXT_CHARS else body[:UNIT_TEXT_CHARS] + "..."
    return row


def row_of(u: Rec | None, f: Rec | None, documents: Documents, *, by_id: Mapping[str, Rec] | None = None,
           places: Places | None = None) -> Rec:
    """One search hit, as small as it can be: a fact row gives the fact line (get_fact has its source text); a unit row (no
    fact) gives the source text. Fields at their usual value are left out."""
    if f is not None:
        row = fact_row(u, f, documents, by_id=by_id)
        where = where_of(places, f) if places is not None else ""
        if where:
            row["where"] = where
    else:
        assert u is not None
        row = unit_row(u)
    votes = (u or {}).get("votes")
    if isinstance(votes, list) and len(set(map(str, votes))) > 1:  # only when the extraction's votes disagreed
        row["votes"] = votes
    return row


def _row_key(row: Rec) -> str:
    return text(row, "fact_id") or text(row, "unit_id")


# --- which rows, and in what order ----------------------------------------------------------------------


def rows_of(c: Corpus) -> list[Hit]:
    """Every labelled unit with the fact coded from it (the first citation is the unit a fact was coded from), then the
    facts with no unit (added by the customer)."""
    by_unit: dict[str, Rec] = {}
    for f in c.facts:
        for cit in recs(f, "citations")[:1]:
            if text(cit, "id") in c.labels:
                by_unit.setdefault(text(cit, "id"), f)
    rows: list[Hit] = [(u, by_unit.get(uid)) for uid, u in c.labels.items()]
    placed = {text(f, "fact_id") for f in by_unit.values()}
    rows += [(None, f) for f in c.facts if text(f, "fact_id") not in placed]
    return rows


def heading_key(heading: str) -> str:
    """A heading as a section search compares it: lower case, punctuation as spaces, so "3.17 Proposal Format" (as the
    contents page writes it) finds "3.17. Proposal Format" (as the document does)."""
    return " ".join(re.sub(r"[^0-9a-z]+", " ", heading.lower()).split())


def section_known(c: Corpus, section: str) -> bool:
    """Whether any row of the bid sits in a section whose heading holds `section` (as a search by section matches it)."""
    want = heading_key(section)
    return any(want in heading_key(section_of(u, f)) for u, f in rows_of(c))


def _fact_passes(q: Query, f: Rec) -> bool:
    if q.category and f["category"] != q.category:
        return False
    if q.flag and q.flag not in strs(f, "flags"):
        return False
    if q.status and f["status"] != q.status:
        return False
    return q.edited is None or f["edited"] == q.edited


def passes(q: Query, hit: Hit, want_section: str) -> bool:
    u, f = hit
    if q.label and (u or {}).get("label") != q.label:
        return False
    if want_section and want_section not in heading_key(section_of(u, f)):
        return False
    if f is not None and text(f, "fact_id") == q.exclude and q.exclude:  # related facts leave out the fact itself
        return False
    if f is None:
        return all(v is None for v in (q.category, q.flag, q.status, q.edited))  # a fact filter needs a fact
    return _fact_passes(q, f)


def weights(query: set[str], rows: list[set[str]]) -> dict[str, float]:
    """Inverse-frequency weight of each query term over the searched rows, so a word that is in almost every row counts for
    little and a rare word counts for more."""
    n = max(len(rows), 1)
    return {t: math.log(1 + n / (1 + sum(1 for r in rows if t in r))) for t in query}


def _terms(u: Rec | None, f: Rec | None) -> tuple[set[str], set[str], set[str]]:
    """The terms of a row: its unit text and section heading, its fact line, and the texts its fact cites."""
    unit = search_terms(text(u or {}, "text")) | search_terms(section_of(u, f))
    line = search_terms(text(f, "text")) if f else set()
    cited: set[str] = set().union(*(search_terms(text(c, "text")) for c in recs(f, "citations"))) if f else set()
    return unit, line, cited


def score_rows(query: set[str], kept: list[tuple[int, Rec | None, Rec | None]]) -> list[Scored]:
    """The rows that share a term with the query, each as (-score, -matched terms, position, unit, fact)."""
    parts = [_terms(u, f) for _, u, f in kept]
    w = weights(query, [a | b | c for a, b, c in parts])
    scored: list[Scored] = []
    for (i, u, f), (unit, line, cited) in zip(kept, parts):
        hit = query & (unit | line | cited)
        if hit:
            s = sum(w[t] ** 2 * (1.0 + FACT_TEXT_BOOST * (t in line)) for t in hit)
            scored.append((-s, -len(hit), i, u, f))
    return scored


def ranked(c: Corpus, q: Query) -> list[Scored]:
    """The rows a query selects, best first. A named section is read whole in document order: the query does not choose
    rows. With a query, rows far below the best match are left out."""
    want_section = heading_key(q.section)
    terms = search_terms(q.query)
    kept = [(i, u, f) for i, (u, f) in enumerate(rows_of(c)) if passes(q, (u, f), want_section)]
    if want_section or not (terms or q.near):
        return [(0, 0, i, u, f) for i, u, f in kept]
    scored = score_rows(terms, kept)
    scored.sort(key=lambda t: t[:3])
    if scored:
        floor = -scored[0][0] * MIN_RELATIVE_SCORE
        scored = [t for t in scored if -t[0] >= floor]
    return _fused(scored, kept, q.near) if q.near else scored


def _fused(scored: list[Scored], kept: list[tuple[int, Rec | None, Rec | None]], near: Mapping[str, int]) -> list[Scored]:
    """The word ranking and the ranking by meaning as one (reciprocal rank fusion): a row gains 1/(FUSION_K + rank) from each
    ranking it is in, so a fact found only by meaning still gets in, and one found both ways comes first. The filters were
    applied before: a fact by meaning that a filter leaves out stays out."""
    score: dict[int, float] = {}
    rows: dict[int, tuple[Rec | None, Rec | None]] = {}
    for rank, (_, _, i, u, f) in enumerate(scored, start=1):
        score[i] = 1 / (FUSION_K + rank)
        rows[i] = (u, f)
    for i, u, f in kept:
        r = near.get(text(f, "fact_id")) if f is not None else None
        if r is not None:
            score[i] = score.get(i, 0.0) + 1 / (FUSION_K + r)
            rows[i] = (u, f)
    return sorted(((-s, 0, i, *rows[i]) for i, s in score.items()), key=lambda t: t[:3])


# --- the result ------------------------------------------------------------------------------------------


def _plain(c: Corpus, scored: list[Scored], limit: int) -> Rec:
    shown = scored[:limit]
    by_id = {text(f, "fact_id"): f for f in c.everything}
    hits: list[Json] = [row_of(u, f, c.documents, by_id=by_id) for _, _, _, u, f in shown]
    res: Rec = {"count": len(scored), "hits": hits}
    if len(scored) - len(shown):
        res["more"] = len(scored) - len(shown)
    return res


def _expanded(c: Corpus, scored: list[Scored], limit: int, *, sent: set[str]) -> Rec:
    """Each fact hit is its whole point, and what the result sends in full counts as sent: a row sent before comes back as
    its ID. The facts inside a hit are not hits of their own."""
    by_id = {text(f, "fact_id"): f for f in c.everything}
    by_unit = facts_by_unit(c.facts)
    here = frozenset(text(f, "fact_id") for _, _, _, _, f in scored[:limit] if f is not None)  # hits of this result: in full there
    covered: set[str] = set()
    hits: list[Json] = []
    left = 0
    for _, _, _, u, f in scored:
        if f is not None and text(f, "fact_id") in covered:
            continue
        if len(hits) >= limit:
            left += 1
            continue
        row = row_of(u, f, c.documents, by_id=by_id, places=c.places)
        key = _row_key(row)
        seen = bool(key) and key in sent
        sent.add(key)
        if f is not None:
            p = points.point(f, by_id, c.conflicts, documents=c.documents)
            inside = {text(m, "fact_id") for m in recs(p, "members")} | {text(sub(e, "fact"), "fact_id") for e in recs(p, "linked")}
            covered |= inside  # the rest of its point is in this hit, or was sent with it before
            if not seen:
                row.update(points.point_parts(p, text(f, "fact_id")))
                row.update(list_items(c.places, f, by_unit=by_unit, sent=sent, here=here))  # its facts are not yet sent: their text shows
                sent |= inside
        hits.append({("fact_id" if row.get("fact_id") else "unit_id"): key, "sent_before": True} if seen else row)
    res: Rec = {"count": len(hits) + left, "hits": hits}
    if left:
        res["more"] = left
    return res


def search_one(c: Corpus, q: Query, sent: set[str], *, expand: bool = True) -> Rec:
    """Search the labelled text of the whole bid. With `expand`, a fact hit is its whole point and what it returns counts as
    sent this turn; a search that names a section returns every row of it. `more` counts the matches not shown."""
    scored = ranked(c, q)
    limit = limit_of(q.limit, SECTION_LIMIT if q.section.strip() else SEARCH_LIMIT)
    res = _expanded(c, scored, limit, sent=sent) if expand else _plain(c, scored, limit)
    if not c.labels:
        res["note"] = "This run has no labelled text, so only facts were searched."
    return res


def _multi_note(q: Query, asked: int, entries: Sequence[Rec]) -> str:
    """What a search of several queries says about what it cut: queries left out, the per-query cap, and what `more` means."""
    notes = [f"Only the first {MAX_QUERIES} queries were run."] if asked > MAX_QUERIES else []
    if not q.section and q.limit is not None and q.limit > MULTI_QUERY_LIMIT:
        notes.append(f"Each query got at most {MULTI_QUERY_LIMIT} hits, though limit {q.limit} was asked. To see more for one, "
                     "search it alone (query, not queries) with a higher limit, up to 50.")
    if any("more" in e for e in entries):
        notes.append("more is how many matches of that query are not shown. To see them, search that query alone "
                     "(query, not queries) with limit up to 50.")
    return " ".join(notes)


def search(c: Corpus, q: Query, queries: list[str] | None, *, sent: set[str], near: Sequence[Mapping[str, int]] | None = None) -> Rec:
    """One query (`q.query`), or several in one call, so independent lookups cost one model round, not one each. With several,
    each query gets its own hits under the same filters, capped so that several cannot fill the context. `near`, one per
    query in order, is each query's ranking by meaning (chat/vectors.py)."""
    if queries is None:
        return search_one(c, dataclasses.replace(q, near=near[0]) if near else q, sent)
    if not queries:
        raise ToolError("queries must be a non-empty list of strings")
    cap = limit_of(q.limit, SECTION_LIMIT) if q.section else min(limit_of(q.limit, MULTI_QUERY_LIMIT), MULTI_QUERY_LIMIT)
    results: list[Json] = []
    entries: list[Rec] = []
    for n, one in enumerate(queries[:MAX_QUERIES]):
        by_meaning = near[n] if near and n < len(near) else None
        r = search_one(c, Query(one, q.section, q.label, q.category, q.flag, q.status, q.edited, cap, q.exclude, by_meaning), sent)
        entry: Rec = {"query": one, "count": r["count"], "hits": r["hits"]}
        if r.get("more"):
            entry["more"] = r["more"]
        results.append(entry)
        entries.append(entry)
    out: Rec = {"results": results}
    note = _multi_note(q, len(queries), entries)
    if note:
        out["note"] = note
    return out


# --- the ranking Ledger.check uses ---------------------------------------------------------------------------


async def related_facts(ledger: Ledger, fact: Rec, limit: int = MAX_RELATED) -> list[Rec]:
    """The existing facts closest to `fact`, by the chat's search ranking over its text (itself, deleted and replaced facts
    left out): the ones an added fact is checked against. The fact is left out before ranking: it matches its own text best
    and would push its neighbours under the relative score cut-off."""
    corpus = load_corpus(ledger)
    hits = recs(search_one(corpus, Query(query=text(fact, "text"), limit=limit, exclude=text(fact, "fact_id")), set(), expand=False), "hits")
    state = ledger.state()
    out: list[Rec] = []
    for h in hits:
        f = state.get(text(h, "fact_id")) if h.get("fact_id") and h["fact_id"] != fact["fact_id"] else None
        if f is not None and not f.get("deleted") and "replaced" not in strs(f, "flags"):
            out.append(f)
    return out[:limit]


def ranker(ledger: Ledger) -> Ranker:
    """The `Ranker` of `Ledger.check`: the chat's search over the ledger's facts."""

    async def rank(fact: Rec, n: int) -> list[Rec]:
        return await related_facts(ledger, fact, n)

    return rank
