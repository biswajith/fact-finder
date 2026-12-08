"""The current value of every key: settled from the facts that state it (`bid.keys`), then every live `set_value` entry
applied in order. A set value stands over the documents with status "decided"; what it replaced is kept in `earlier`.

A team value a choice retired (a live `retire` entry, DECISIONS 7.5) sets nothing: the value follows the documents, and the
team's value is kept in `earlier` with the document that retired it. The team's entry itself stays live in the log."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..bid import keys
from ..domain.records import Rec, items, sub, text

REASONS = {"correction": "Corrected by the bid team", "update": "Newer information from the bid team or the buyer",
           "decision": "Decided by the bid team"}


def _blank(key: str) -> Rec:
    head, _, tail = key.rpartition(".")
    return {"key": key, "thing": keys.title(head), "attribute": keys.title(tail), "value": "", "status": "", "reason": "",
            "fact_ids": [], "other": [], "earlier": [], "entry_id": None, "review": None}


def _earlier(value: str, status: str, by: Rec | None, *, replaced_at: str, retired_by: str = "") -> Rec:
    """One item of a value's history: the value, when it was replaced, and the entry that had set it (who, when, why: ""
    when it came from the documents)."""
    by = by or {}
    return {"value": value, "replaced_at": replaced_at, "status": status, "entry_id": by.get("id"),
            "source": text(by, "source"), "at": text(by, "at"), "reason": text(by, "reason"), "retired_by": retired_by}


class _Values:
    """The values as the log is applied to them."""

    def __init__(self, settled: Sequence[Rec], live: Sequence[Rec], before: dict[str, Rec]) -> None:
        self.values = {text(v, "key"): {**v, "earlier": [], "entry_id": None, "review": None} for v in settled}
        self.by_id = {text(e, "id"): e for e in live}
        self.retires = {text(e, "target"): e for e in live if e.get("op") == "retire"}
        self.before = before

    def set(self, e: Rec) -> None:
        """One live `set_value` entry applied; the value it replaced goes in `before` under the entry's ID."""
        f = sub(e, "fields")
        key = text(f, "key")
        v = self.values.setdefault(key, _blank(key))
        self.before[text(e, "id")] = {"value": v["value"]}
        retire = self.retires.get(text(e, "id"))
        if retire is not None:  # retired: the documents' value stays, the team's goes to the history
            label = text(sub(retire, "fields"), "label") or "a document"
            v["earlier"] = [*items(v, "earlier"), _earlier(text(f, "value"), "decided", e, replaced_at=text(retire, "at"),
                                                           retired_by=label)]
            return
        if v["value"]:
            had = self.by_id.get(text(v, "entry_id")) if v.get("entry_id") else None
            v["earlier"] = [*items(v, "earlier"), _earlier(text(v, "value"), text(v, "status") or "from the documents", had,
                                                           replaced_at=text(e, "at"))]
        reason = REASONS.get(text(f, "kind"), "Set by the bid team") + (f": {e['reason']}" if e.get("reason") else ".")
        v.update(value=text(f, "value"), status="decided", entry_id=e["id"], reason=reason)


def _mark_facts(facts: Sequence[Rec], values: Mapping[str, Rec]) -> None:
    """Each fact gets `value_now` when its own value is not the current one of its key. A key with several values has no
    current one, so its facts get none."""
    for fact in facts:
        v = values.get(text(fact, "key"))
        fact["value_now"] = None
        if v is not None and v["status"] == "several":
            continue
        settled = v is not None and v["status"] == "decided" and "tentative" in items(fact, "flags")
        if v is not None and text(fact, "value") and (settled or not keys.same(text(fact, "value"), text(v, "value"))):
            fact["value_now"] = {"key": v["key"], "value": v["value"], "status": v["status"]}


def current_values(facts: Sequence[Rec], live: Sequence[Rec], issued: Mapping[str, str] | None = None, *,
                   before: dict[str, Rec] | None = None) -> list[Rec]:
    """The current value of every key. Each fact that states a key gets `value_now` when its own value is no longer the
    current one, so a reader of the fact is told. `before` gets, for each live `set_value` entry, the value it replaced.

    A value is {key, thing, attribute, value, status, reason, fact_ids, other, earlier, entry_id, review}. `status` is
    the documents' (`keys.settle`, and "several"), or "decided" when an entry set it; the ledger marks a decided value
    "under_review" while a team conflict on it is open, with `review` its ID (`replay`). `earlier` items are {value,
    replaced_at, status, entry_id, source, at, reason, retired_by}: who set the value, when and why ("" when it came
    from the documents), and the document label that retired a team value ("" otherwise)."""
    before = {} if before is None else before
    applied = _Values(keys.values(facts, issued), live, before)
    for e in live:
        if e.get("op") == "set_value":
            applied.set(e)
    _mark_facts(facts, applied.values)
    return [applied.values[k] for k in sorted(applied.values)]


__all__ = ["REASONS", "current_values"]
