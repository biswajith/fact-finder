"""CROSSWALK: one model call for the bid. For each block whose facts become rows, the parts of the proposal that answer
it, and the unit that says so when the documents say so.

The choices are given as short codes (P1, W1, ALL, NONE), so the answer names nothing that is not on the list. A place
is "cited" when the model points to a unit of the text it was shown, else "suggested". Nothing here is settled: a person
confirms each block.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from ..domain.units import Unit
from ..text.templates import load
from .model import NONE, Block, Part, Place, place_list

SYSTEM = load("fact_extractor.matrix", "prompts/crosswalk-system.md")

_LINE = re.compile(r"^\s*B(\d+)\s*\|\s*([^|]*)\|\s*(.*)$", re.I)
_UNIT = re.compile(r"\[?(d\d+:[\w.]+)\]?", re.I)


@dataclass(frozen=True)
class Choices:
    codes: dict[str, str]  # code -> target (a part key, `volume:<v>`, `whole`, `none`)
    words: dict[str, str]  # code -> the place in words, as the model reads it
    blocks: dict[str, Block]  # B<n> -> block


def choices(parts: Sequence[Part], blocks: Sequence[Block]) -> Choices:
    listed = place_list(parts)
    by_key = {p.key: p for p in parts}
    words = {}
    for code, target, said in listed:
        p = by_key.get(target)
        limit = f" ({p.limit})" if p and p.limit else ""
        crit = f"; scored under {', '.join(p.criteria)}" if p and p.criteria else ""
        words[code] = said + limit + crit
    return Choices({c: t for c, t, _ in listed}, words, {f"B{i}": b for i, b in enumerate(blocks, 1)})


def place_lines(ch: Choices) -> list[str]:
    """The PLACES section both CROSSWALK and PLACE send."""
    return ["PLACES"] + [f"{code}: {said}" for code, said in ch.words.items()]


def targets_of(field: str, ch: Choices) -> tuple[list[str], bool]:
    """The places a field of codes names (`P1; W2`), and whether every code was known. NONE stands alone."""
    codes = [c.strip().upper() for c in re.split(r"[;,]", field) if c.strip()]
    targets = [ch.codes[c] for c in codes if c in ch.codes]
    return ([NONE] if NONE in targets else targets), len(targets) == len(codes)


def user_message(ch: Choices, evidence: Sequence[tuple[str, Unit]], *, first_words: Mapping[str, str],
                 doc_labels: Mapping[int, str]) -> str:
    lines = [*place_lines(ch), "", "BLOCKS"]
    for code, b in ch.blocks.items():
        lines.append(f"{code}: {doc_labels.get(b.doc_no, b.doc_no)} | {b.label} ({b.kind}): {first_words.get(b.key, '')}")
    lines += ["", "TEXT"] + [f"[{uid}] {u.text}" for uid, u in evidence]
    return "\n".join(lines)


def parse(raw: str, ch: Choices, *, evidence: Collection[str]) -> tuple[dict[str, Place], list[str]]:
    """Each block's proposed place, keyed by block key, and the lines that could not be used. A place is "cited" when
    the model points to a unit of the TEXT it was shown; whether that unit says so is for the person who confirms it."""
    out: dict[str, Place] = {}
    problems: list[str] = []
    for line in (raw or "").splitlines():
        m = _LINE.match(line.strip().strip("`"))
        if m is None:
            if line.strip():
                problems.append(f"unreadable: {line.strip()}")
            continue
        block = ch.blocks.get(f"B{m.group(1)}")
        targets, known = targets_of(m.group(2), ch)
        if block is None or not known:
            problems.append(f"unknown block or code: {line.strip()}")
        if block is None or not targets:
            continue
        found = _UNIT.search(m.group(3))
        cite = found.group(1).lower() if found else ""
        out[block.key] = Place(tuple(targets), "cited", cite) if cite in evidence else Place(tuple(targets), "suggested")
    return out, problems
