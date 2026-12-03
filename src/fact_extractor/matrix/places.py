"""PLACE: the per-row suggestion, for the rows a block does not settle: the rows of the buyer's form (the form goes in
its own part, but each row is also answered in the narrative) and requirements in background blocks. Batches of rows,
one call each. Every answer is a suggestion; a person confirms it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..text.templates import load
from .crosswalk import Choices, place_lines, targets_of
from .model import Place, Row

BATCH = 60

SYSTEM = load("fact_extractor.matrix", "prompts/places-system.md")

_LINE = re.compile(r"^\s*R(\d+)\s*\|\s*([^|]*)", re.I)


_EXCLUDES = re.compile(r"\b(exclud\w*|out of scope|not in scope|outside the scope|not (?:be )?part of)\b", re.I)


def out_of_scope(units: Sequence[str]) -> list[str]:
    """The sentences of the buyer's scope that say what the work leaves out."""
    return [u for u in units if _EXCLUDES.search(u)]


def user_message(ch: Choices, rows: Sequence[Row], *, excluded: Sequence[str] = ()) -> str:
    lines = place_lines(ch)
    if excluded:
        lines += ["", "OUT OF SCOPE"] + [f"- {u}" for u in excluded]
    lines += ["", "ROWS"] + [f"R{i}: {r.ref}: {r.text}" for i, r in enumerate(rows, 1)]
    return "\n".join(lines)


def parse(raw: str, ch: Choices, rows: Sequence[Row]) -> tuple[dict[str, Place], list[str]]:
    out: dict[str, Place] = {}
    problems: list[str] = []
    for line in (raw or "").splitlines():
        m = _LINE.match(line.strip().strip("`"))
        i = int(m.group(1)) - 1 if m else -1
        targets, _ = targets_of(m.group(2), ch) if m else ([], False)
        if not 0 <= i < len(rows) or not targets:
            if line.strip():
                problems.append(f"unreadable, or an unknown row or code: {line.strip()}")
            continue
        out[rows[i].key] = Place(tuple(targets), "suggested")
    return out, problems
