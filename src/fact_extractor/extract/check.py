"""CHECK: the places where the document disagrees with itself. The task text and a small parser for its line
format, `Q|what disagrees|side 1|IDs of side 1|side 2|IDs of side 2|`, which is read leniently and then checked against the
units it cites. The older shape, `Q|what disagrees|IDs|`, is still read (no sides).

A line is kept when it is a Q line that cites units of this document. It is marked for review (its `problems`)
when its format is off, its wording is empty, fewer than two sides are given, a side has no wording or no units, or a
figure in the wording is not in the units it cites.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.categories import FLAGS
from ..domain.types import UnitId
from ..domain.units import UNIT_ID as UNIT_ID  # re-exported: the tests name it here
from ..domain.units import Unit, kind_of_id
from ..text import missing_values
from ..text.templates import load

CHECK_TASK = load("fact_extractor.extract", "prompts/check-task.md")


@dataclass(frozen=True)
class Side:
    """One position the document takes: its words and the units that state it."""

    text: str
    ids: tuple[str, ...]


@dataclass(frozen=True)
class CheckLine:
    """One contradiction the model reported."""

    text: str
    ids: tuple[str, ...]  # every unit of every side, in the order given
    problems: tuple[str, ...]  # empty when the line passed every check
    note: str = ""
    sides: tuple[Side, ...] = ()  # empty for a line in the older shape (no sides)


def _looks_like_ids(field: str) -> bool:
    parts = [p.strip().strip("[]") for p in field.split(",") if p.strip()]
    return bool(parts) and all(kind_of_id(p) for p in parts)


def split_fields(raw: str) -> list[str]:
    """The fields of a line, with one slip the model makes put right: a stray code before END ("S|END|39")."""
    fields = raw.split("|")
    if len(fields) >= 3 and fields[1].strip().upper() == "END" and fields[2].strip().isdigit():
        fields = fields[1:]
    return fields


def _ids_of(field: str) -> list[str]:
    """The IDs a field lists, without brackets and without a flag written among them ("p9.13,mandatory")."""
    ids = [i.strip().strip("[]") for i in field.split(",")]
    return [i for i in ids if i and i.lower() not in FLAGS]


def parse_ids_and_note(fields: Sequence[str]) -> tuple[list[str], str]:
    """The IDs of an older-shape line and its note. A flag written into the IDs field ("p9.13,mandatory") belongs in the note."""
    ids = [i.strip().strip("[]") for i in fields[2].split(",")] if len(fields) > 2 else []
    ids = [i for i in ids if i]
    note = fields[3].strip() if len(fields) > 3 else ""
    stray = [i for i in ids if i.lower() in FLAGS]
    if stray:
        ids = [i for i in ids if i.lower() not in FLAGS]
        note = ", ".join(dict.fromkeys([n.strip() for n in note.split(",") if n.strip()] + [s.lower() for s in stray]))
    return ids, note


def _missing(fact: str, ids: Sequence[str], anchors: Mapping[UnitId, Unit]) -> str:
    """The figures of `fact` that none of the cited units holds, as a sentence part ("" when all are there)."""
    known = [anchors[UnitId(i)] for i in ids if UnitId(i) in anchors]
    missing = missing_values(fact, [u.text for u in known] + [u.section for u in known]) if fact else set()
    return ", ".join(sorted(m.removeprefix("date:").removeprefix("time:") for m in missing))


def _is_sided(fields: Sequence[str]) -> bool:
    """A line with sides: after the wording comes a side's words, then its IDs. An older line has the IDs right away."""
    return len(fields) >= 4 and not _looks_like_ids(fields[2]) and (len(fields) >= 5 or _looks_like_ids(fields[3]))


def _older_line(fields: Sequence[str], anchors: Mapping[UnitId, Unit]) -> CheckLine | None:
    ids, note = parse_ids_and_note(fields)
    if not (ids and all(i in anchors for i in ids)):
        return None
    fact = fields[1].strip() if len(fields) > 1 else ""
    problems: list[str] = []
    if len(fields) not in (3, 4):  # a missing empty note at the end ("Q|x|p1.2") is accepted
        problems.append(f"expected 4 fields separated by |, got {len(fields)}")
    if not fact:
        problems.append("empty fact")
    if shown := _missing(fact, ids, anchors):
        problems.append(f"numbers not in the cited text: {shown}")
    return CheckLine(fact, tuple(ids), tuple(problems), note)


def _side(n: int, words: str, field: str, *, anchors: Mapping[UnitId, Unit], problems: list[str]) -> Side:
    """Side `n` of a line: its words and the units it cites that are in the document. What is wrong is added to `problems`."""
    listed = list(dict.fromkeys(_ids_of(field)))
    known = [i for i in listed if UnitId(i) in anchors]
    if unknown := [i for i in listed if i not in known]:
        problems.append(f"side {n}: unknown IDs {', '.join(unknown)}")
    if not known:
        problems.append(f"side {n}: no IDs")
    if not words.strip():
        problems.append(f"side {n}: no words")
    elif shown := _missing(words.strip(), known, anchors):
        problems.append(f"side {n}: numbers not in the cited text: {shown}")
    return Side(words.strip(), tuple(known))


def _sided_line(fields: Sequence[str], anchors: Mapping[UnitId, Unit]) -> CheckLine | None:
    fact = fields[1].strip()
    rest = list(fields[2:])
    if rest and not rest[-1].strip():  # the closing | leaves an empty last field
        rest.pop()
    problems: list[str] = []
    if len(rest) % 2:
        problems.append("a side needs its words and its IDs, in pairs")
        rest.pop()
    if not fact:
        problems.append("empty fact")
    sides = [_side(n, w, f, anchors=anchors, problems=problems) for n, (w, f) in enumerate(zip(rest[::2], rest[1::2]), start=1)]
    if len(sides) < 2:
        problems.append("fewer than 2 sides")
    ids = tuple(dict.fromkeys(i for sd in sides for i in sd.ids))
    if not ids:
        return None
    if shown := _missing(fact, ids, anchors):
        problems.append(f"numbers not in the cited text: {shown}")
    return CheckLine(fact, ids, tuple(problems), "", tuple(sides))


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
        line = _sided_line(fields, anchors) if _is_sided(fields) else _older_line(fields, anchors)
        if line is not None:
            out.append(line)
    return out
