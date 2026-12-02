"""CROSSWALK: one model call for the bid. For each block whose facts become rows, the parts of the proposal that answer
it, and the unit that says so when the documents say so.

The choices are given as short codes (P1, W1, ALL, NONE), so the answer names nothing that is not on the list. Code
keeps a citation only when the unit is one the model was shown and it names the block or the part ("Attachment A goes
in Volume 3"); otherwise the place is kept as the model's suggestion. Nothing here is settled: a person confirms each
block.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from ..domain.units import Unit
from .model import NONE, Block, Part, Place, place_list

SYSTEM = """You are a bid manager mapping a request for proposals onto the proposal that answers it.

You get:
- PLACES: the parts of the proposal the buyer prescribes, each with a code (P1, P2, ...), the whole of each volume
  (W1, ...), ALL for the whole proposal, and NONE.
- BLOCKS: the blocks of the buyer's documents whose content the proposal must answer, each with a code (B1, ...), its
  kind and its first words.
- TEXT: the buyer's instructions and evaluation sections, one unit a line, `[unit id] text`.

For each block, write one line:
B<n> | <the places that answer it, codes separated by ;> | <unit id that says so, or ->

How to choose:
- Use the buyer's own word when the TEXT says where a block is answered (a section that "must address" it, a form
  that goes in a volume, a criterion that scores it under a part). Give that unit id.
- When the TEXT does not say, choose the part a bid manager would answer it in, and write - for the unit.
- A block of formatting or packaging rules for the whole proposal or a whole volume is ALL or that volume.
- A form the proposer returns is answered in the part that holds that form.
- NONE when no part of the proposal answers the block: delivery (due date, portal, file names), actions before the
  due date, conduct rules.
- Name every part that answers the block; most blocks have one.

Write one line for every block, and nothing else."""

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
