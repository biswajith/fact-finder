"""The Overview the assistant lays out for a bid's first read (docs/DECISIONS.md 10.11, the planned Overview), in code, with no model.

`plan_overview(bid)` lays the eight system cards out at once, as soon as the reading finishes and before any card is written: all
shown, in the order of the reader's role (`profiles.py`), dealt into the two columns. It writes the layout (`overview.json`, through
`layout.py`) and the sidecar (`arrangement.py`).

`settle(bid)` is the "left off" rule, run once after the first batch of cards (the runner calls it when a batch ends): a card whose
answer cites no fact is hidden, but only when every system card has been written and the reader has not arranged the Overview. Gates,
Submission and Key dates are never hidden, and a card that failed is kept (nothing says it is empty). The layout the assistant made
(`agent_layout`) takes the hides too, so the way back keeps them. Every "why" line is a template filled from counts.

What else the assistant would add (a card for a kind of document read, library cards) is offered as suggestions (`suggestions.py`).
"""

from __future__ import annotations

from ..bid.manifest import Bid
from ..domain.records import Rec, recs, strs, text
from ..domain.types import Json
from . import arrangement, card_results, profiles
from . import layout as L
from . import widgets as w
from .card_defs import SYSTEM, SYSTEM_IDS

TITLES = {c.id: c.title for c in SYSTEM}


def _why(key: str, *, kind: str, said: str) -> Rec:
    return {"key": key, "title": TITLES[key], "kind": kind, "text": said}


def _first_why(key: str) -> Rec:
    if key in arrangement.ALWAYS:
        return _why(key, kind="kept", said=f"{TITLES[key]} kept: it is always shown")
    return _why(key, kind="kept", said=f"{TITLES[key]} kept: it was not written, so nothing says it is empty")


def plan_overview(bid: Bid, *, role: str = profiles.DEFAULT_ROLE) -> Rec:
    """Lay a new bid's Overview out: the eight system cards in the role's order. A bid the assistant already laid out is left as it is
    (its sidecar is returned)."""
    with bid.lock:
        existing = arrangement.read(bid)
        if existing is not None:
            return existing
        profiles.checked_role(role)
        columns = profiles.deal(profiles.ordered(role, {k: k for k in L.CARDS}))
        plan: Rec = {"planned_by": arrangement.PLANNED_BY, "planned_at": w.now(), "role": role, "arranged_by_reader": False,
                     "standard": False, "settled": False, "agent_layout": arrangement.layout_json(columns, []),
                     "why": [_first_why(k) for k in L.CARDS], "left_off": [], "declined": []}
        L.save(bid.paths, columns, [], widgets=w.card_ids(bid))
        arrangement.write(bid, plan)
        return plan


def _left_off(bid: Bid) -> dict[str, int] | None:
    """The system cards whose written answer cites no fact, and how many facts each of the others cites; None while a system card has no
    result yet (the first batch is not over). A failed card is kept."""
    results = card_results.read_all(bid)
    if any(k not in results for k in SYSTEM_IDS):
        return None
    return {k: len(r.cited) for k, r in results.items() if k in SYSTEM_IDS and not r.error}


def _why_lines(plan: Rec, cited: dict[str, int]) -> list[Json]:
    """The sidecar's lines with the cards just settled: left off with its reason, or kept with how many facts its answer cites."""
    lines = {text(x, "key"): x for x in recs(plan, "why")}
    for key, n in cited.items():
        if key in arrangement.ALWAYS:
            continue
        said = f"{TITLES[key]} kept: its answer cites {n} facts" if n else f"{TITLES[key]} left off: its answer cites no fact"
        lines[key] = _why(key, kind="kept" if n else "left_off", said=said)
    return [*lines.values()]


def settle(bid: Bid) -> Rec | None:
    """After the first batch of a new bid's cards: hide each card whose answer cites no fact, only if the reader has not arranged.
    Does nothing (None) for a bid the assistant did not lay out, one already settled, one the reader arranged, and while a system card
    has no result. Returns the sidecar as written."""
    with bid.lock:
        plan = arrangement.read(bid)
        if plan is None or plan.get("settled") is True or plan.get("arranged_by_reader") is True:
            return None
        cited = _left_off(bid)
        if cited is None:
            return None
        left = [k for k, n in cited.items() if n == 0 and k not in arrangement.ALWAYS]
        columns, hidden = arrangement.agent_columns(plan)
        shown = [k for k in arrangement.reading_order(columns) if k not in left and k not in hidden]
        dealt = profiles.deal(shown)
        left_off: list[Json] = [*dict.fromkeys([*strs(plan, "left_off"), *left])]
        settled: Rec = {**plan, "settled": True, "left_off": left_off, "why": _why_lines(plan, cited),
                        "agent_layout": arrangement.layout_json(dealt, [*hidden, *left])}
        arrangement.write(bid, settled)
        if plan.get("standard") is not True:
            L.save(bid.paths, dealt, [*hidden, *left], widgets=w.card_ids(bid))
        return settled
