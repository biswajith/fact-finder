"""What each document changed in the bid, read from the effective state. Pure: no file, no model.

A later document changes facts in the build: the ladder marks a fact `replaced` (with `replaced_by`, or none when the
document removes it) and records the relation on both facts. This reads those marks from the replayed facts, so a rejected
relation (the build is derived again without it), a choice that is undone, or a flag a person took off drops out. Nothing is
stored: the Changes page derives it each time, and the ledger stays the record of what people and the chat did.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..bid import keys
from ..bid.labels import name_of
from ..bid.ladder import NOT_RESTATED, STALE
from ..bid.manifest import BidDocument, Manifest
from ..bid.order import issue_order
from ..domain.records import Rec, as_list, is_replaced, rec_list, recs, strs, sub, text
from .replay import State
from .voices import voice

_LINKS = ("REPLACES", "DISAGREES")  # the kinds that leave a replacing fact behind (REMOVES leaves none)


def key_name(key: str) -> str:
    """How a key reads on its own: "proposal.due" is "Proposal due"."""
    head, _, tail = key.rpartition(".")
    return f"{keys.title(head)} {keys.title(tail).lower()}" if head else keys.title(tail)


def _relation(fact: Rec, kinds: Sequence[str], *, source: str = "") -> Rec | None:
    """The live relation of one of `kinds` that points at the fact (from the fact `source`, when given)."""
    return next((r for r in recs(fact, "relations") if not r.get("rejected") and text(r, "kind") in kinds
                 and text(sub(r, "to"), "fact_id") == text(fact, "fact_id")
                 and (not source or text(sub(r, "from"), "fact_id") == source)), None)


def _changed(state: State) -> list[tuple[Rec, Rec | None, str]]:
    """Every fact a later document replaced or removed: (the old fact, the fact that replaced it or None, the doc_id)."""
    out: list[tuple[Rec, Rec | None, str]] = []
    for f in state.visible():
        if not is_replaced(f):
            continue
        by = state.get(text(f, "replaced_by")) if text(f, "replaced_by") else None
        if by is not None:
            rel = _relation(f, _LINKS, source=text(by, "fact_id"))
            if rel is not None and text(by, "doc_id") != text(f, "doc_id"):
                out.append((f, by, text(by, "doc_id")))
        elif not text(f, "replaced_by"):
            rel = _relation(f, ("REMOVES",))
            if rel is not None:
                out.append((f, None, text(sub(rel, "from"), "doc_id")))
    return out


def _value_change(old: Rec, new: Rec | None) -> Rec | None:
    """The key's move from the old fact to the new one, None when the old fact has no key and value, the new one gives the key
    no value (the ladder keeps the old fact then: see `_kept`) or says the same again."""
    key = text(old, "key")
    if not key or not text(old, "value") or new is None or text(new, "key") != key or not text(new, "value"):
        return None
    if keys.same(text(old, "value"), text(new, "value")):
        return None
    return {"key": key, "name": key_name(key), "before": text(old, "value"), "after": text(new, "value"),
            "fact_id": text(new, "fact_id")}


def _kept(state: State, doc_id: str) -> list[Rec]:
    """The keyed facts this document's statement would have replaced but gave no value for: still current, `stale` says so."""
    return [{"key": text(f, "key"), "name": key_name(text(f, "key")), "value": text(f, "value"), "fact_id": text(f, "fact_id")}
            for f in state.visible()
            if text(f, "key") and not is_replaced(f) and text(f, "stale").startswith(NOT_RESTATED)
            and any(not r.get("rejected") and text(r, "kind") in _LINKS and text(sub(r, "to"), "fact_id") == text(f, "fact_id")
                    and text(sub(r, "from"), "doc_id") == doc_id for r in recs(f, "relations"))]


def _entry(state: State, d: BidDocument, *, at: str, changed: list[tuple[Rec, Rec | None, str]], stale: Mapping[str, int],
           docs: Sequence[BidDocument]) -> Rec:
    values: list[Rec] = []
    replaced: list[Rec] = []
    removed: list[Rec] = []
    for old, new, _ in (c for c in changed if c[2] == d.doc_id):
        moved = _value_change(old, new)
        if new is None:
            removed.append({"fact_id": text(old, "fact_id"), "text": text(old, "text")})
        elif moved is not None and all(v["key"] != moved["key"] for v in values):
            values.append(moved)
        else:
            replaced.append({"fact_id": text(old, "fact_id"), "text": text(old, "text"), "by_fact_id": text(new, "fact_id"),
                             "by_text": text(new, "text")})
    own = {text(f, "fact_id") for f in state.facts if text(f, "doc_id") == d.doc_id}
    added = {text(r, "id") for f in state.visible() for r in recs(f, "relations")
             if text(r, "kind") == "ADDS" and not r.get("rejected") and text(sub(r, "from"), "doc_id") == d.doc_id}
    raised: list[Rec] = [{"id": c["id"], "title": c["title"], "said": as_list(_said(state, c, own=own, docs=docs))}
                         for c in state.conflicts if _is_documents(c) and c["status"] == "open" and own & set(strs(c, "fact_ids"))]
    return {"doc_no": d.no, "doc_id": d.doc_id, "label": name_of(d), "at": at, "values": as_list(values),
            "replaced": as_list(replaced), "removed": as_list(removed), "kept": as_list(_kept(state, d.doc_id)),
            "stale": stale.get(d.doc_id, 0), "added": len(added),
            "settled": [{"id": c["id"], "title": c["title"]} for c in state.conflicts if text(c, "closed_by") == d.doc_id],
            "raised": as_list(raised), "corrections": as_list(_corrections(state, d.doc_id))}


_CHOSEN = {0: "applied", 1: "kept", 2: "asked the buyer"}  # the options of a team conflict (`bid.team`), in order


def _correction_status(c: Rec) -> str:
    if c["status"] == "open":
        return "asked the buyer" if c.get("asked") else "asked"
    option = sub(c, "resolution").get("option")
    if not isinstance(option, int) or isinstance(option, bool):
        return "kept"  # an answer of the team's own, or a later document settled it: the team's value was not retired
    return _CHOSEN.get(option, "applied")


def _corrections(state: State, doc_id: str) -> list[Rec]:
    """The team corrections this document was weighed against (its team conflicts): `{conflict_id, title, key | fact_id,
    ours, theirs, status}`, `status` "applied", "asked", "kept" or "asked the buyer"."""
    out: list[Rec] = []
    for c in state.conflicts:
        opts = rec_list(c.get("options"))
        if c.get("origin") != "team" or text(c, "doc_id") != doc_id or len(opts) < 2:
            continue
        change = next(iter(rec_list(opts[0].get("changes"))), {})
        if change.get("op") == "retire":
            about: Rec = {"key": text(change, "key")}
            theirs = _their_values(state, c)
        else:
            about, theirs = {"fact_id": text(change, "fact_id")}, text(opts[0], "text")
        out.append({"conflict_id": text(c, "id"), "title": text(c, "title"), **about, "ours": text(opts[1], "text"),
                    "theirs": theirs, "status": _correction_status(c)})
    return out


def _their_values(state: State, c: Rec) -> str:
    """The value or values the document gives the key: those of its facts on the key that are not replaced (else all of them),
    each once, joined with "or". Not the first option's text, which on a disputed key is a sentence about the documents."""
    facts = [f for i in strs(c, "fact_ids") if (f := state.get(i)) is not None]
    values = [text(f, "value") for f in ([f for f in facts if not is_replaced(f)] or facts) if text(f, "value")]
    return " or ".join(dict.fromkeys(values))


def _is_documents(c: Rec) -> bool:
    """A conflict between documents (`conflicts.json`) or between the buyer's sources for a key; not a fact that contradicts
    itself, not one the team or the chat raised, and not a team correction (`corrections` lists those)."""
    return (c["kind"] == "document" and c.get("origin") != "team") or c.get("origin") == "key"


def _said(state: State, conflict: Rec, *, own: set[str], docs: Sequence[BidDocument]) -> list[str]:
    """Who said each fact of the conflict that is this document's own, when it is someone's voice."""
    found = [f for i in strs(conflict, "fact_ids") if i in own and (f := state.get(i)) is not None]
    said = (text(voice(f, docs), "said") for f in found)
    return [s for s in said if s]


def _stale(state: State, changed: list[tuple[Rec, Rec | None, str]], order: Sequence[str]) -> dict[str, int]:
    """The facts left `section partly replaced`, counted for the last document that changed a fact of the same document:
    the stored relations do not say which section a document touched, so the later one takes them."""
    last: dict[str, str] = {}
    for old, _, by in changed:
        src = text(old, "doc_id")
        if src not in last or order.index(by) > order.index(last[src]):
            last[src] = by
    out: dict[str, int] = {}
    for f in state.visible():
        if text(f, "stale") == STALE and text(f, "doc_id") in last:
            out[last[text(f, "doc_id")]] = out.get(last[text(f, "doc_id")], 0) + 1
    return out


def document_changes(state: State, manifest: Manifest, at: Mapping[str, str] | None = None) -> list[Rec]:
    """One entry for each document, in the order they were issued. `at` is when each document was read, by doc_id.

    `values` are the keys whose value moved to this document, `{key, name, before, after, fact_id}`; `kept` are
    the keyed facts it replaced the place of but gave no value for, which stay current (`{key, name, value, fact_id}`). `replaced` are the other facts it replaced
    (`{fact_id, text, by_fact_id, by_text}`), `removed` those it removed, `stale` how many facts it left partly replaced,
    `added` how many facts it adds, `settled` the conflicts it settled and `raised` the open conflicts that hold a fact of
    its own, between documents or sources of a key (`{id, title, said}`: `said` is who said each, from `voices`).
    `corrections` are the team corrections it was weighed against (`_corrections`)."""
    docs = issue_order(manifest)
    order = [d.doc_id for d in docs]
    changed = [c for c in _changed(state) if c[2] in order]
    stale = _stale(state, changed, order)
    return [_entry(state, d, at=(at or {}).get(d.doc_id, ""), changed=changed, stale=stale, docs=manifest.documents) for d in docs]


__all__ = ["document_changes", "key_name"]
