"""CHECK: the places where the document disagrees with itself. The task text and a small parser for its line
format, `Q|side 1 vs side 2|ID,ID|`, which is read leniently and then checked against the units it cites.

A line is kept when it is a Q line that cites units of this document. It is marked for review (its `problems`)
when its format is off, its wording is empty, or a figure in it is not in the cited units.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.categories import FLAGS
from ..domain.types import UnitId
from ..domain.units import UNIT_ID as UNIT_ID  # re-exported: the tests name it here
from ..domain.units import Unit, kind_of_id
from ..text import missing_values

CHECK_TASK = """TASK CHECK
Find every place where the RFP disagrees with itself. Look most carefully at:
- dates that differ for the same event
- page limits, copy counts, or file formats that differ
- a requirement that a later section changes or removes
- a value in a table that differs from the same value in the text
- a form named in one place and missing from the forms list
- evaluation points or weights that do not add up, or criteria named differently in two places
- a contract term in the RFP that differs from the sample contract
- a reference to a section, article, form, or attachment that is blank, missing, or numbered differently
- two different cut-off or as-of dates for the same data

For each disagreement write one line:
Q|side 1 vs side 2, in under 30 words|ID of side 1,ID of side 2|
Do not report differences in wording that mean the same thing.
After the last line write: END|number of lines. If there is none, write only: END|0"""


@dataclass(frozen=True)
class CheckLine:
    """One contradiction the model reported."""

    text: str
    ids: tuple[str, ...]
    problems: tuple[str, ...]  # empty when the line passed every check
    note: str = ""


def _looks_like_ids(field: str) -> bool:
    parts = [p.strip().strip("[]") for p in field.split(",") if p.strip()]
    return bool(parts) and all(kind_of_id(p) for p in parts)


def split_fields(raw: str) -> list[str]:
    """The fields of a line, with the two slips the model makes put right: a stray code before END
    ("S|END|39"), and a `|` inside the wording ("D|Proposal due|2026-08-28|p3.3|": when the IDs field is not
    IDs but a later one is, the fields between are the wording)."""
    fields = raw.split("|")
    if len(fields) >= 3 and fields[1].strip().upper() == "END" and fields[2].strip().isdigit():
        fields = fields[1:]
    if len(fields) >= 4 and not _looks_like_ids(fields[2]):
        for k in range(3, len(fields)):
            if _looks_like_ids(fields[k]):
                fact = ": ".join(f.strip() for f in fields[1:k] if f.strip())
                return [fields[0], fact, fields[k], "|".join(fields[k + 1:])]
    return fields


def parse_ids_and_note(fields: Sequence[str]) -> tuple[list[str], str]:
    """The IDs of a line and its note. A flag written into the IDs field ("p9.13,mandatory") belongs in the note."""
    ids = [i.strip().strip("[]") for i in fields[2].split(",")] if len(fields) > 2 else []
    ids = [i for i in ids if i]
    note = fields[3].strip() if len(fields) > 3 else ""
    stray = [i for i in ids if i.lower() in FLAGS]
    if stray:
        ids = [i for i in ids if i.lower() not in FLAGS]
        note = ", ".join(dict.fromkeys([n.strip() for n in note.split(",") if n.strip()] + [s.lower() for s in stray]))
    return ids, note


def _problems(fields: Sequence[str], fact: str, ids: Sequence[str], *, anchors: Mapping[UnitId, Unit]) -> tuple[str, ...]:
    out: list[str] = []
    if len(fields) not in (3, 4):  # a missing empty note at the end ("Q|x|p1.2") is accepted
        out.append(f"expected 4 fields separated by |, got {len(fields)}")
    if not fact:
        out.append("empty fact")
    known = [anchors[UnitId(i)] for i in ids]
    missing = missing_values(fact, [u.text for u in known] + [u.section for u in known]) if fact else set()
    if missing:
        shown = ", ".join(sorted(m.removeprefix("date:").removeprefix("time:") for m in missing))
        out.append(f"numbers not in the cited text: {shown}")
    return tuple(out)


def parse_check(text: str, anchors: Mapping[UnitId, Unit]) -> list[CheckLine]:
    """The Q lines of a CHECK answer that cite units of the document, up to the END line."""
    out: list[CheckLine] = []
    for raw in (ln.strip() for ln in text.splitlines()):
        if not raw or raw.startswith("```"):
            continue
        fields = split_fields(raw)
        if fields[0].strip().upper() == "END":
            break
        if fields[0].strip().upper() != "Q":
            continue
        ids, note = parse_ids_and_note(fields)
        if ids and all(i in anchors for i in ids):
            fact = fields[1].strip() if len(fields) > 1 else ""
            out.append(CheckLine(fact, tuple(ids), _problems(fields, fact, ids, anchors=anchors), note))
    return out
