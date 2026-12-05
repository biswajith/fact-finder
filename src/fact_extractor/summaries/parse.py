"""Reading a model's answer into rows: the fixed rows of a section, and the key-dates events.

`parse_brief` always gives one row for each row name. A model that cites each item on its own may repeat a row once per item,
or separate the items' fact numbers with semicolons: the repeats are joined into one row (items separated by semicolons), and
any run of non-digits separates fact numbers. A change the bid team made is cited by its ID (C1), beside the fact numbers. An item that only says something is not stated ("bonds not stated") rests on no
fact and is dropped; a row left with no items is not stated.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.records import Rec, text
from ..domain.types import Json
from .check import passes
from .fingerprint import Change

NOT_STATED = re.compile(r"\bnot stated\W*$", re.IGNORECASE)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


CHANGE_ID = re.compile(r"\bC(\d+)\b", re.IGNORECASE)


def change_ids(raw: str) -> list[str]:
    """The IDs of the changes a model cited (C1, c2), in order, each once, written as C<n>."""
    return list(dict.fromkeys(f"C{int(n)}" for n in CHANGE_ID.findall(raw)))


def fact_numbers(raw: str, count: int) -> list[int]:
    """The 1-based fact numbers a model cited, in order, each once. A range such as 3-5 cites every number in it; anything
    else that is not a digit separates numbers. Numbers outside 1..count are dropped. A change ID (C1) is not a fact number."""
    out: list[int] = []
    for a, b in re.findall(r"(\d+)(?:\s*[-–—]\s*(\d+))?", CHANGE_ID.sub(" ", raw)):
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


def _cited(raw: str, facts: Sequence[Rec], changes: Sequence[Change]) -> tuple[list[Rec], list[Change]]:
    """The facts and the changes a citation cell names; an ID that is not in the list is dropped."""
    by_id = {c.id: c for c in changes}
    return [facts[n - 1] for n in fact_numbers(raw, len(facts))], [by_id[i] for i in change_ids(raw) if i in by_id]


def _collect(answer: str, facts: Sequence[Rec], rows: Sequence[str], *, changes: Sequence[Change]
             ) -> dict[str, tuple[list[str], list[Rec], list[Change]]]:
    """Per row name: the item bodies the model wrote for it, and the facts and changes it cited."""
    parts: dict[str, tuple[list[str], list[Rec], list[Change]]] = {}
    names = {row_name(r): r for r in rows}
    for line in answer.splitlines():
        p = _fields(line)
        row = names.get(row_name(p[0]))
        if row is None or len(p) < 2:
            continue
        found = [t.strip() for t in " ".join(p[1].split()).split(";")]
        body = "; ".join(t for t in found if t and not NOT_STATED.search(t))
        bodies, cited, said = parts.setdefault(row, ([], [], []))
        if not body:
            continue
        bodies.append(body)
        more, made = _cited(p[2] if len(p) > 2 else "", facts, changes)
        cited += [f for f in more if f not in cited]
        said += [c for c in made if c not in said]
    return parts


def _row_changes(made: Sequence[Change]) -> list[Json]:
    return [c.as_row() for c in made]


def parse_brief(answer: str, facts: Sequence[Rec], rows: Sequence[str], *, changes: Sequence[Change] = ()) -> list[Rec]:
    """The section's rows, always: {row, text, fact_ids, changes, checked}. A row is `checked` when it cites facts or changes
    and every number in it is in them (see `check.passes`)."""
    got: dict[str, Rec] = {}
    for row, (bodies, cited, made) in _collect(answer, facts, rows, changes=changes).items():
        body = "; ".join(bodies)
        ids: list[Json] = [text(f, "fact_id") for f in cited] if body else []
        got[row] = {"row": row, "text": body, "fact_ids": ids, "changes": _row_changes(made) if body else [],
                    "checked": bool(body) and passes(body, cited, made)}
    blank: list[Json] = []
    return [got.get(r, {"row": r, "text": "", "fact_ids": blank, "changes": blank, "checked": False}) for r in rows]


def parse_dates(answer: str, facts: Sequence[Rec], changes: Sequence[Change] = ()) -> list[Rec]:
    """The Key dates rows: {row: YYYY-MM-DD or "", time, text, fact_ids, changes, checked}, dated ones in time order and then
    the undated ones as written. A row is `checked` when it cites facts or changes and its date, time and every figure in its
    text are in them (and it gives no value the bid team replaced as the current one); the page shows the cited facts for a row
    that is not, so a date the model made up is never shown as the RFP's."""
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
        cited, made = _cited(p[3] if len(p) > 3 else "", facts, changes)
        claim = " ".join(x for x in (day, clock, event) if x)
        ids: list[Json] = [text(f, "fact_id") for f in cited]
        rows.append({"row": day, "time": clock, "text": event, "fact_ids": ids, "changes": _row_changes(made),
                     "checked": passes(claim, cited, made)})
    return sorted(rows, key=lambda r: (text(r, "row") or "9999", text(r, "time") or "99:99"))  # stable: undated keep their order
