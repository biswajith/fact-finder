"""Reading a model's answer into rows: the fixed rows of a section, and the key-dates events.

`parse_brief` always gives one row for each row name. A model that cites each item on its own may repeat a row once per item,
or separate the items' fact numbers with semicolons: the repeats are joined into one row (items separated by semicolons), and
any run of non-digits separates fact numbers. An item that only says something is not stated ("bonds not stated") rests on no
fact and is dropped; a row left with no items is not stated.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.records import Rec, text
from ..domain.types import Json
from .check import passes

NOT_STATED = re.compile(r"\bnot stated\W*$", re.IGNORECASE)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def fact_numbers(raw: str, count: int) -> list[int]:
    """The 1-based fact numbers a model cited, in order, each once. A range such as 3-5 cites every number in it; anything
    else that is not a digit separates numbers. Numbers outside 1..count are dropped."""
    out: list[int] = []
    for a, b in re.findall(r"(\d+)(?:\s*[-–—]\s*(\d+))?", raw):
        lo, hi = int(a), int(b or a)
        for n in range(max(lo, 1), min(hi, count) + 1) if lo <= hi else (lo, hi):
            if 1 <= n <= count and n not in out:
                out.append(n)
    return out


def row_name(raw: str) -> str:
    """A row name as the model wrote it, without the markup or numbering around it: "**1. Deadline:**" -> "deadline"."""
    return re.sub(r"^[\s*_#>\-\d.)]*|[\s*_:]*$", "", raw).lower()


def _fields(line: str) -> list[str]:
    return [x.strip() for x in line.split("|")]


def _collect(answer: str, facts: Sequence[Rec], rows: Sequence[str]) -> dict[str, tuple[list[str], list[Rec]]]:
    """Per row name: the item bodies the model wrote for it, and the facts it cited."""
    parts: dict[str, tuple[list[str], list[Rec]]] = {}
    names = {row_name(r): r for r in rows}
    for line in answer.splitlines():
        p = _fields(line)
        row = names.get(row_name(p[0]))
        if row is None or len(p) < 2:
            continue
        found = [t.strip() for t in " ".join(p[1].split()).split(";")]
        body = "; ".join(t for t in found if t and not NOT_STATED.search(t))
        bodies, cited = parts.setdefault(row, ([], []))
        if not body:
            continue
        bodies.append(body)
        for n in fact_numbers(p[2] if len(p) > 2 else "", len(facts)):
            if facts[n - 1] not in cited:
                cited.append(facts[n - 1])
    return parts


def parse_brief(answer: str, facts: Sequence[Rec], rows: Sequence[str]) -> list[Rec]:
    """The section's rows, always: {row, text, fact_ids, checked}. A row is `checked` when it cites facts and every number in
    it is in those facts."""
    got: dict[str, Rec] = {}
    for row, (bodies, cited) in _collect(answer, facts, rows).items():
        body = "; ".join(bodies)
        ids: list[Json] = [text(f, "fact_id") for f in cited] if body else []
        got[row] = {"row": row, "text": body, "fact_ids": ids, "checked": bool(body) and passes(body, cited)}
    blank: list[Json] = []
    return [got.get(r, {"row": r, "text": "", "fact_ids": blank, "checked": False}) for r in rows]


def parse_dates(answer: str, facts: Sequence[Rec]) -> list[Rec]:
    """The Key dates rows: {row: YYYY-MM-DD or "", time, text, fact_ids, checked}, dated ones in time order and then the
    undated ones as written. A row is `checked` when it cites facts and its date, time and every figure in its text are in
    those facts; the page shows the cited facts for a row that is not, so a date the model made up is never shown as the RFP's."""
    rows: list[Rec] = []
    for line in answer.splitlines():
        p = _fields(line)
        if len(p) < 3 or p[0].upper() == "END":
            continue
        day, clock, event = p[0], p[1], " ".join(p[2].split())
        if not event or NOT_STATED.search(event):
            continue
        day = day if DATE_RE.match(day) else ""
        clock = clock.zfill(5) if TIME_RE.match(clock) else ""
        cited = [facts[n - 1] for n in fact_numbers(p[3] if len(p) > 3 else "", len(facts))]
        claim = " ".join(x for x in (day, clock, event) if x)
        ids: list[Json] = [text(f, "fact_id") for f in cited]
        rows.append({"row": day, "time": clock, "text": event, "fact_ids": ids, "checked": passes(claim, cited)})
    return sorted(rows, key=lambda r: (text(r, "row") or "9999", text(r, "time") or "99:99"))  # stable: undated keep their order
