"""A fact is one part of a "point": the rest of its list or table, the facts of other documents linked to it, and the conflicts
about it. The chat's `search` and `get_fact` return the whole point, so the model never answers from one row of eight, or from
one side of a disagreement.

Pure code over plain data: no model, no file. The caller passes the facts it has.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import document_order

PLAYBOOK_NAMES = {
    "rfp": "RFP", "reissued-rfp": "reissued RFP", "change-addendum": "change addendum", "qa-addendum": "Q&A addendum",
    "fill-in-template": "fill-in template", "call-transcript": "call transcript", "deal-notes": "deal notes",
}
_SIDES = {"buyer": "buyer", "other-buyer": "the buyer's adviser", "ours": "our side", "other": "another party"}

# a relation as the member of the point sees it: the member is the `to` end, or the `from` end
_TO_END = {"REPLACES": "replaced by", "REMOVES": "removed by", "CONFIRMS": "confirmed by", "CLARIFIES": "clarified by",
           "DISAGREES": "disagreed with by", "ADDS": "added to by"}
_FROM_END = {"REPLACES": "replaces", "REMOVES": "removes", "CONFIRMS": "confirms", "CLARIFIES": "clarifies",
             "DISAGREES": "disagrees with", "ADDS": "adds to"}
_FIRST = ("DISAGREES", "REPLACES")  # the kinds that decide an answer: listed first when the cap cuts
MAX_LINKED = 12


@dataclass(frozen=True)
class DocInfo:
    """What the chat knows of a document of the bid."""

    file_name: str
    playbook: str


Documents = Mapping[int, DocInfo]


def _playbook_name(key: str) -> str:
    name = key.split("@")[0]
    return PLAYBOOK_NAMES.get(name, name.replace("-", " "))


def doc_no(fact: Rec) -> int:
    value = fact.get("doc_no")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _speaker(cite: Rec) -> str:
    """One citation's speaker: "Tom Kessler (buyer)", the side alone when the name is not known, "" when neither is."""
    side, name = _SIDES.get(text(cite, "side"), ""), text(cite, "speaker")
    return f"{name} ({side or 'side not known'})" if name else side


def _speaking(fact: Rec) -> str:
    """Who was speaking, by name and side, from the fact's citations. The name is given so the model never borrows one
    from a neighbouring fact."""
    who = list(dict.fromkeys(w for w in map(_speaker, recs(fact, "citations")) if w))
    return (" and ".join(who) + " speaking") if who else "speaker's side not known"


def doc_name(no: int, playbook: str) -> str:
    """A document as the chat names it: `d2 change addendum` (its number and its type)."""
    return f"d{no} {_playbook_name(playbook.split('@')[0])}".strip()


def source_label(fact: Rec, documents: Documents) -> str:
    """Where a fact comes from, for the model to read: the document, its type and, for a call, who was speaking.
    "" for a bid with no documents on record, or an unknown document."""
    no = doc_no(fact)
    doc = documents.get(no) if documents and no else None
    if doc is None:
        return ""
    playbook = (doc.playbook or text(fact, "playbook")).split("@")[0]
    name = doc_name(no, playbook)
    level = fact.get("level")
    lv = f"level {level}" if level else ""
    if playbook == "call-transcript":
        return f"{name}, {_speaking(fact)}" + (f" ({lv})" if lv else "")
    kind = "our own notes" if playbook == "deal-notes" else "buyer document"
    return f"{name} ({kind}" + (f", {lv}" if lv else "") + ")"


def first_page(fact: Rec) -> Json:
    cites = recs(fact, "citations")
    return cites[0].get("page_label") if cites else None


def brief(f: Rec, documents: Documents | None = None, facts_by_id: Mapping[str, Rec] | None = None) -> Rec:
    """A fact in a line of keys. `source`, `replaced` and `stale` are there only when they apply; with `facts_by_id`, a
    replaced fact also gives the text of the fact that replaced it."""
    out: Rec = {"fact_id": f["fact_id"], "category": f["category"], "flags": f["flags"], "status": f["status"],
                "text": f["text"], "page": first_page(f), "edited": f["edited"], "deleted": f["deleted"]}
    source = source_label(f, documents or {})
    if source:
        out["source"] = source
    mark_replaced(out, f, facts_by_id)
    if f.get("stale"):
        out["stale"] = f["stale"]
    return out


def add_value(row: Rec, f: Rec) -> None:
    """A fact that states a keyed value says so. When its own value is no longer the current one it says which is; when
    the sources disagree and a person must choose (needs_review), the value picked for now is no current value: it says
    the value is disputed, and the fact's own value still stands."""
    if not f.get("key"):
        return
    row["key"] = f["key"]
    now = sub(f, "value_now")
    if not now:
        return
    if text(now, "status") == "needs_review":
        row["disputed_value"] = (f"sources disagree on {f['key']}: this fact states {f.get('value')}, another states "
                                 f"{now['value']}; a person must choose, so neither replaces the other (get_values lists them)")
    else:
        row["current_value"] = f"{now['value']} (this fact states {f.get('value')}; get_values has why the value differs)"


def mark_replaced(out: Rec, f: Rec, facts_by_id: Mapping[str, Rec] | None = None) -> None:
    """A replaced fact says so, and names the fact that replaced it when one did, with its text when `facts_by_id` has it,
    so the answer can say what replaced it without another lookup."""
    if "replaced" not in strs(f, "flags"):
        return
    out["replaced"] = True
    by = text(f, "replaced_by")
    if by:
        out["replaced_by"] = by
        if facts_by_id and by in facts_by_id:
            out["replaced_by_text"] = text(facts_by_id[by], "text")


def _members(fact: Rec, facts_by_id: Mapping[str, Rec]) -> tuple[str, str, list[Rec]]:
    gid, kind = text(fact, "group_id"), text(fact, "group_kind")
    if gid and kind in ("list", "same"):
        found = [f for f in facts_by_id.values() if f.get("group_id") == gid and not f.get("deleted")]
        if not any(f["fact_id"] == fact["fact_id"] for f in found):
            found.append(fact)
        found = document_order(found)
        if len(found) > 1:
            return kind, text(fact, "group_title"), found
    return "fact", "", [fact]


@dataclass(frozen=True)
class _Point:
    """What a point's links are made against: every fact, the members, the documents."""

    facts_by_id: Mapping[str, Rec]
    ids: set[str]
    documents: Documents
    many: bool  # the point has more than one member: an entry says which member it belongs to


def _link(member: Rec, r: Rec, p: _Point) -> Rec | None:
    """The entry of one relation of a member, or None when it does not stand or leads back into the point."""
    if r.get("rejected"):
        return None
    to_end = text(sub(r, "to"), "fact_id") == member["fact_id"]
    from_end = text(sub(r, "from"), "fact_id") == member["fact_id"]
    if not (to_end or from_end):
        return None
    other_id = text(sub(r, "from" if to_end else "to"), "fact_id")
    other = p.facts_by_id.get(other_id)
    words = (_TO_END if to_end else _FROM_END).get(text(r, "kind"))
    if other is None or other.get("deleted") or other_id in p.ids or words is None:
        return None
    entry: Rec = {"relation": words}
    if p.many:
        entry["of"] = member["fact_id"]
    entry["fact"] = brief(other, p.documents, p.facts_by_id)
    return entry


def _linked(members: Sequence[Rec], facts_by_id: Mapping[str, Rec], documents: Documents) -> list[tuple[int, Rec]]:
    """The facts linked to any member, one hop: (0 for a kind that decides an answer, else 1) and the entry."""
    p = _Point(facts_by_id, {text(m, "fact_id") for m in members}, documents, len(members) > 1)
    found: list[tuple[int, int, Rec]] = []
    seen: set[tuple[str, str, str]] = set()
    for m in members:
        for r in recs(m, "relations"):
            entry = _link(m, r, p)
            if entry is None:
                continue
            key = (text(m, "fact_id"), text(sub(entry, "fact"), "fact_id"), text(entry, "relation"))
            if key not in seen:
                seen.add(key)
                found.append((0 if text(r, "kind") in _FIRST else 1, len(found), entry))
    found.sort(key=lambda t: t[:2])
    return [(w, e) for w, _, e in found]


def point(fact: Rec, facts_by_id: Mapping[str, Rec], conflicts: Sequence[Rec], *, documents: Documents | None = None,
          max_linked: int = MAX_LINKED) -> Rec:
    """The complete thing `fact` belongs to: its group's members (a list or table, or one point restated), the facts linked to
    any member by a relation that stands (one hop, not followed further), and the open conflicts that name a member.
    `more_linked` appears when the cap cut."""
    documents = documents or {}
    kind, title, members = _members(fact, facts_by_id)
    ids = {text(m, "fact_id") for m in members}
    found = _linked(members, facts_by_id, documents)
    members_json: list[Json] = [brief(m, documents, facts_by_id) for m in members]
    linked: list[Json] = [e for _, e in found[:max_linked]]
    open_conflicts: list[Json] = [{"id": c["id"], "title": c["title"], "status": c["status"]}
                                  for c in conflicts if c.get("status") == "open" and ids & set(strs(c, "fact_ids"))]
    out: Rec = {"kind": kind, "title": title, "members": members_json, "linked": linked, "conflicts": open_conflicts}
    if len(found) > max_linked:
        out["more_linked"] = len(found) - max_linked
    return out


def point_parts(p: Rec, fact_id: str) -> Rec:
    """The keys a hit or a fact carries from its point: `list` or `same` (title and the other members), `linked`,
    `more_linked` and `conflicts`; keys with nothing in them are left out."""
    out: Rec = {}
    if p["kind"] in ("list", "same"):
        others: list[Json] = [m for m in recs(p, "members") if m["fact_id"] != fact_id]
        out[str(p["kind"])] = {"title": p["title"], "items": others}
    if p["linked"]:
        out["linked"] = p["linked"]
        if p.get("more_linked"):
            out["more_linked"] = p["more_linked"]
    if p["conflicts"]:
        out["conflicts"] = p["conflicts"]
    return out
