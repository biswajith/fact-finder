"""The three lists an outline must account for, read from the bid, never from the model.

Requirements: every row of the compliance matrix (in it, placed outside the proposal, or not placed yet), and every current
buyer requirement or submission-layout fact (category R or S) that no row holds. Criteria: the distinct criteria of the parts. Pass/fail conditions: every current
buyer gate or exclusion fact. A row the team excluded is not an item; a fact held by an excluded row is not one either.

A "current buyer fact" is a fact of `ledger.state().visible()` (not deleted) of level 1 (a buyer document; a call is
level 2 and later), not flagged `replaced`. A fact with no level counts as level 1.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from ..domain.records import Rec, is_replaced, number, strs, text
from ..ledger import Ledger
from ..matrix import View
from ..matrix.model import Row
from ..matrix.rows import priority_of
from .model import Item

GATE_CODES = ("G", "X")
REQUIREMENT_CODES = ("R", "S")  # S: how the response is laid out and submitted; a writer or the bid manager needs it too


def current_facts(ledger: Ledger) -> list[Rec]:
    """The buyer's facts in force, in the bid's order."""
    return [f for f in ledger.state().visible() if number(f, "level", 1) == 1 and not is_replaced(f)]


def _row_item(r: Row) -> Item:
    return Item(f"row:{r.key}", "requirement", r.ref, r.text, r.fact_ids, r.units, r.priority, "matrix", r.place.targets,
                "matrix" if r.place.targets else "")


def _fact_item(f: Rec, kind: str, places: tuple[str, ...] = ()) -> Item:
    fid = text(f, "fact_id")
    prefix = "fact" if kind == "requirement" else "gate"
    return Item(f"{prefix}:{fid}", kind, fid, text(f, "text"), (fid,), (), priority_of("", strs(f, "flags")), "fact", places,
                "matrix" if places else "")


def requirements(facts: Sequence[Rec], view: View) -> list[Item]:
    """The rows (in the matrix, outside it, not placed), then the requirement and layout facts no row holds."""
    shown = [*view.rows, *view.outside, *view.unplaced]
    held = {fid for r in [*shown, *view.excluded] for fid in r.fact_ids}
    loose = [f for f in facts if text(f, "category") in REQUIREMENT_CODES and text(f, "fact_id") not in held]
    return [*(_row_item(r) for r in shown), *(_fact_item(f, "requirement") for f in loose)]


def criteria(view: View) -> list[Item]:
    """Each distinct criterion of the parts once, in first-seen order, placed at the parts that carry it."""
    carried: dict[str, list[str]] = {}
    for p in view.parts:
        for c in p.criteria:
            carried.setdefault(c, []).append(p.key)
    return [Item(f"criterion:{c}", "criterion", "", c, (), (), "", "matrix", tuple(keys), "matrix") for c, keys in carried.items()]


def _union(targets: Iterable[Iterable[str]]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(t for ts in targets for t in ts))


def gates(facts: Sequence[Rec], view: View) -> list[Item]:
    """Each gate or exclusion fact, placed where the rows that hold it are placed (the union), else not placed."""
    shown = [*view.rows, *view.outside, *view.unplaced]
    out: list[Item] = []
    for f in (f for f in facts if text(f, "category") in GATE_CODES):
        places = _union(r.place.targets for r in shown if text(f, "fact_id") in r.fact_ids)
        out.append(_fact_item(f, "gate", places))
    return out


def build_lists(ledger: Ledger, view: View) -> list[Item]:
    """Requirements, then criteria, then pass/fail conditions. A gate inside a requirement row is an item of both lists."""
    facts = current_facts(ledger)
    return [*requirements(facts, view), *criteria(view), *gates(facts, view)]
