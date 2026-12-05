"""The current value of every key: settled from the facts that state it (`bid.keys`), then every live `set_value` entry
applied in order. A set value stands over the documents with status "decided"; what it replaced is kept in `earlier`.

One exception to "later means issue date" (DECISIONS 7.5): between a bid-team change and a document, the time decides.
A document added to the bid after the team's last change of a key replaces it when the documents' value for the key
differs; the team's value goes to `earlier`. A change made after the document wins again."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..bid import keys
from ..domain.records import Rec, items, strs, sub, text

REASONS = {"correction": "Corrected by the bid team", "update": "Newer information from the bid team or the buyer",
           "decision": "Decided by the bid team"}


def _blank(key: str) -> Rec:
    head, _, tail = key.rpartition(".")
    return {"key": key, "thing": keys.title(head), "attribute": keys.title(tail), "value": "", "status": "", "reason": "",
            "fact_ids": [], "other": [], "earlier": [], "entry_id": None}


def _set(values: dict[str, Rec], e: Rec, before: dict[str, Rec]) -> None:
    """One live `set_value` entry applied to the values; the value it replaced goes in `before` under the entry's ID."""
    f = sub(e, "fields")
    key = text(f, "key")
    v = values.get(key)
    if v is None:
        v = values[key] = _blank(key)
    before[text(e, "id")] = {"value": v["value"]}
    if v["value"]:
        v["earlier"] = [*items(v, "earlier"), {"value": v["value"], "replaced_at": e.get("at"), "status": text(v, "status") or "from the documents"}]
    reason = REASONS.get(text(f, "kind"), "Set by the bid team") + (f": {e['reason']}" if e.get("reason") else ".")
    v.update(value=text(f, "value"), status="decided", entry_id=e["id"], reason=reason)


def _later_documents(settled: Sequence[Rec], facts: Sequence[Rec], added: Mapping[str, str]) -> dict[str, list[tuple[str, str]]]:
    """For each key, `(added_at, doc_id)` of the documents whose facts give the documents' value, the earliest first."""
    doc_of = {text(f, "fact_id"): text(f, "doc_id") for f in facts}
    out: dict[str, list[tuple[str, str]]] = {}
    for v in settled:
        docs = {doc_of.get(i, "") for i in strs(v, "fact_ids")}
        out[text(v, "key")] = sorted((added[d], d) for d in docs if added.get(d))
    return out


def _replaced_by_document(v: Rec, documents: Rec, *, added_at: str, label: str) -> None:
    """The team's value of `v` replaced by the documents' value `documents`, added to the bid at `added_at`."""
    v["earlier"] = [*items(v, "earlier"), {"value": v["value"], "replaced_at": added_at, "status": "set by the bid team"}]
    v.update(value=documents["value"], status=documents["status"], fact_ids=documents["fact_ids"], other=documents["other"],
             reason=f"Replaced by {label or 'a document'}, added after the bid team's change", entry_id=None)


def _mark_facts(facts: Sequence[Rec], values: Mapping[str, Rec]) -> None:
    """Each fact gets `value_now` when its own value is not the current one of its key."""
    for fact in facts:
        v = values.get(text(fact, "key"))
        fact["value_now"] = None
        settled = v is not None and v["status"] == "decided" and "tentative" in items(fact, "flags")
        if v is not None and text(fact, "value") and (settled or not keys.same(text(fact, "value"), text(v, "value"))):
            fact["value_now"] = {"key": v["key"], "value": v["value"], "status": v["status"]}


def current_values(facts: Sequence[Rec], live: Sequence[Rec], issued: Mapping[str, str] | None = None, *,
                   added: Mapping[str, str] | None = None, labels: Mapping[str, str] | None = None,
                   before: dict[str, Rec] | None = None) -> list[Rec]:
    """The current value of every key. Each fact that states a key gets `value_now` when its own value is no longer the
    current one, so a reader of the fact is told. `before` gets, for each live `set_value` entry, the value it replaced.
    `added` maps a doc_id to when the document was added to the bid, `labels` to its short name."""
    before = {} if before is None else before
    by_documents = keys.values(facts, issued)
    values = {text(v, "key"): {**v, "earlier": [], "entry_id": None} for v in by_documents}
    documents = {text(v, "key"): v for v in by_documents}
    later = _later_documents(by_documents, facts, added or {})
    team_at: dict[str, str] = {}  # the keys whose value now is the team's, and when it was set

    def release(key: str, until: str | None) -> None:
        """The documents of `key` added before `until` (all when None) are weighed against the team's change."""
        while later.get(key) and (until is None or later[key][0][0] < until):
            at, doc_id = later[key].pop(0)
            v = values[key]
            if key in team_at and at > team_at[key] and not keys.same(text(v, "value"), text(documents[key], "value")):
                _replaced_by_document(v, documents[key], added_at=at, label=(labels or {}).get(doc_id, ""))
                del team_at[key]

    for e in live:
        if e.get("op") == "set_value":
            key = text(sub(e, "fields"), "key")
            release(key, text(e, "at"))
            _set(values, e, before)
            if e.get("at"):
                team_at[key] = text(e, "at")
            else:
                team_at.pop(key, None)
    for key in list(team_at):
        release(key, None)
    _mark_facts(facts, values)
    return [values[k] for k in sorted(values)]


__all__ = ["REASONS", "current_values"]
