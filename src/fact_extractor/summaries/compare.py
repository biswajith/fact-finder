"""A comparison a write-up makes from a table (the highest, the lowest, higher, lower), recomputed from the table's own cells
(DECISIONS 1.17). A model that read the table can say "Year 1 is the highest" when Year 5 is; the cells cannot.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..domain.tables import WholeTable

_NUMBER = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")
_UNITS = {"h": 1, "hr": 1, "hrs": 1, "hour": 1, "hours": 1, "day": 24, "days": 24, "week": 168, "weeks": 168}
_AGGREGATE = re.compile(r"^(total|sum|average|mean|overall|grand total)\b", re.I)
KINDS = ("highest", "lowest", "higher", "lower")


@dataclass(frozen=True)
class Comparison:
    kind: str  # one of KINDS
    across: str  # "rows": several rows within one column; "columns": several columns within one row
    within: str  # the column header (across rows) or the row's first cell (across columns) that holds the values
    answer: tuple[str, ...]  # highest/lowest: every item claimed; higher/lower: the one item
    than: str = ""  # higher/lower: the item it is compared with


@dataclass(frozen=True)
class Outcome:
    status: str  # confirmed, corrected, unchecked
    fixed: str = ""  # corrected: the comparison as the table states it
    rows: tuple[str, ...] = ()  # corrected: the row units the fixed comparison rests on


def value(cell: str) -> float | None:
    """A cell as a number: £1,250 -> 1250, 97.8% -> 97.8, 3 days -> 72 (hours). None for n/a and the like."""
    m = _NUMBER.search(cell)
    if not m:
        return None
    n = float(m.group().replace(",", ""))
    unit = re.match(r"\s*([a-z]+)", cell[m.end():].lower())
    return n * _UNITS.get(unit.group(1), 1) if unit else n


def _find(labels: list[str], wanted: str) -> int | None:
    w = " ".join(wanted.split()).lower()
    norm = [" ".join(x.split()).lower() for x in labels]
    if w in norm:
        return norm.index(w)
    hits = [i for i, x in enumerate(norm) if w and x and (x.startswith(w) or w.startswith(x))]
    return hits[0] if len(hits) == 1 else None


@dataclass(frozen=True)
class _Line:
    """The values a comparison is made over: a label, a cell and the row unit it is in, for each item."""

    labels: list[str]
    cells: list[str]
    rows: list[str]


def _line(c: Comparison, t: WholeTable) -> _Line | None:
    row_labels = [cells[0] if cells else "" for cells in t.cells]
    if c.across == "rows":
        col = _find(t.header, c.within)
        if col is None:
            return None
        return _Line(row_labels, [cells[col] for cells in t.cells], [r.id for r in t.rows])
    r = _find(row_labels, c.within)
    if r is None:
        return None
    return _Line(t.header, t.cells[r], [t.rows[r].id] * len(t.header))


def _items(line: _Line, across: str) -> dict[int, float]:
    """The numeric items compared: totals and averages left out, and the row label column when comparing columns."""
    out = {}
    for i, (label, cell) in enumerate(zip(line.labels, line.cells)):
        v = value(cell)
        if v is not None and not _AGGREGATE.match(label) and not (across == "columns" and i == 0):
            out[i] = v
    return out


def _extreme(c: Comparison, line: _Line, vals: dict[int, float]) -> Outcome:
    best = (max if c.kind == "highest" else min)(vals.values())
    winners = [i for i, v in vals.items() if v == best]
    claimed = {k for k in (_find(line.labels, a) for a in c.answer) if k is not None}
    if claimed == set(winners):
        return Outcome("confirmed")
    names = " and ".join(f"{line.labels[i]} ({line.cells[i]})" for i in winners)
    return Outcome("corrected", f"The {c.kind} {c.within} is {names}.", tuple(dict.fromkeys(line.rows[i] for i in winners)))


def _pair(c: Comparison, line: _Line, vals: dict[int, float]) -> Outcome:
    a, b = _find(line.labels, c.answer[0] if c.answer else ""), _find(line.labels, c.than)
    if a is None or b is None or a not in vals or b not in vals:
        return Outcome("unchecked")
    if (vals[a] > vals[b]) if c.kind == "higher" else (vals[a] < vals[b]):
        return Outcome("confirmed")
    rel = "higher than" if vals[a] > vals[b] else "lower than" if vals[a] < vals[b] else "the same as"
    return Outcome("corrected", f"For {c.within}, {line.labels[a]} ({line.cells[a]}) is {rel} {line.labels[b]} ({line.cells[b]}).",
                   tuple(dict.fromkeys((line.rows[a], line.rows[b]))))


def recompute(c: Comparison, t: WholeTable) -> Outcome:
    """Whether the table bears the comparison out; when it does not, what the table says instead."""
    line = _line(c, t)
    vals = _items(line, c.across) if line is not None else {}
    if line is None or len(vals) < 2:
        return Outcome("unchecked")
    return _extreme(c, line, vals) if c.kind in ("highest", "lowest") else _pair(c, line, vals)
