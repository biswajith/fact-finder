"""The current value of every key: settled from the facts that state it (`bid.keys`), then every live `set_value` entry
applied in order. A set value stands over the documents with status "decided"; what it replaced is kept in `earlier`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..bid import keys
from ..domain.records import Rec, items, sub, text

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


def current_values(facts: Sequence[Rec], live: Sequence[Rec], issued: Mapping[str, str] | None = None, *,
                   before: dict[str, Rec] | None = None) -> list[Rec]:
    """The current value of every key. Each fact that states a key gets `value_now` when its own value is no longer the
    current one, so a reader of the fact is told. `before` gets, for each live `set_value` entry, the value it replaced."""
    before = {} if before is None else before
    values = {text(v, "key"): {**v, "earlier": [], "entry_id": None} for v in keys.values(facts, issued)}
    for e in live:
        if e.get("op") == "set_value":
            _set(values, e, before)
    for fact in facts:
        v = values.get(text(fact, "key"))
        fact["value_now"] = None
        settled = v is not None and v["status"] == "decided" and "tentative" in items(fact, "flags")
        if v is not None and text(fact, "value") and (settled or not keys.same(text(fact, "value"), text(v, "value"))):
            fact["value_now"] = {"key": v["key"], "value": v["value"], "status": v["status"]}
    return [values[k] for k in sorted(values)]


__all__ = ["REASONS", "current_values"]
