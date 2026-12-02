"""PLACE: the per-row suggestion, for the rows a block does not settle: the rows of the buyer's form (the form goes in
its own part, but each row is also answered in the narrative) and requirements in background blocks. Batches of rows,
one call each. Every answer is a suggestion; a person confirms it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from .crosswalk import Choices
from .model import NONE, Part, Place, Row

BATCH = 60

SYSTEM = """You are a bid manager deciding where in the proposal each requirement is answered.

You get PLACES, the parts of the proposal with a code each (P1, ...), the whole of each volume (W1, ...), ALL for the
whole proposal and NONE; and ROWS, requirements with a code each (R1, ...).

For each row write one line:
R<n> | <codes of the parts that answer it, separated by ;>

Choose the narrative part whose subject and evaluation criteria the requirement belongs to. A row of a form the
proposer fills in is also answered where the narrative covers that topic; name that part, not the form. Name more than
one part only when the requirement is clearly answered in both. NONE only when no part of the proposal answers it.

OUT OF SCOPE, when given, is what the buyer's documents leave out of the work. A row that asks for something out of
scope is an exception the proposer must explain: name the part for exceptions or assumptions, if there is one.

Write one line for every row, and nothing else."""

_LINE = re.compile(r"^\s*R(\d+)\s*\|\s*([^|]*)", re.I)


_EXCLUDES = re.compile(r"\b(exclud\w*|out of scope|not in scope|outside the scope|not (?:be )?part of)\b", re.I)


def out_of_scope(units: Sequence[str]) -> list[str]:
    """The sentences of the buyer's scope that say what the work leaves out."""
    return [u for u in units if _EXCLUDES.search(u)]


def user_message(ch: Choices, parts: Mapping[str, Part], rows: Sequence[Row], *, excluded: Sequence[str] = ()) -> str:
    lines = ["PLACES"]
    for code, target in ch.codes.items():
        p = parts.get(target)
        if p is not None:
            crit = f"; scored under {', '.join(p.criteria)}" if p.criteria else ""
            lines.append(f"{code}: {p.key}: {p.title}{crit}")
        else:
            lines.append(f"{code}: {target}")
    if excluded:
        lines += ["", "OUT OF SCOPE"] + [f"- {u}" for u in excluded]
    lines += ["", "ROWS"] + [f"R{i}: {r.ref}: {r.text}" for i, r in enumerate(rows, 1)]
    return "\n".join(lines)


def parse(raw: str, ch: Choices, rows: Sequence[Row]) -> tuple[dict[str, Place], list[str]]:
    out: dict[str, Place] = {}
    problems: list[str] = []
    for line in (raw or "").splitlines():
        m = _LINE.match(line.strip().strip("`"))
        if not m:
            if line.strip():
                problems.append(f"unreadable: {line.strip()}")
            continue
        i = int(m.group(1)) - 1
        codes = [c.strip().upper() for c in re.split(r"[;,]", m.group(2)) if c.strip()]
        targets = [ch.codes[c] for c in codes if c in ch.codes]
        if not 0 <= i < len(rows) or not targets:
            problems.append(f"unknown row or code: {line.strip()}")
            continue
        out[rows[i].key] = Place((NONE,) if NONE in targets else tuple(targets), "suggested")
    return out, problems
