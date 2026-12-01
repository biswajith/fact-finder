"""CROSSWALK: one model call for the bid. For each block whose facts become rows, the parts of the proposal that answer
it, and the unit that says so when the documents say so.

The choices are given as short codes (P1, W1, ALL, NONE), so the answer names nothing that is not on the list. Code
keeps a citation only when the unit is one the model was shown and it names the block or the part ("Attachment A goes
in Volume 3"); otherwise the place is kept as the model's suggestion. Nothing here is settled: a person confirms each
block.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.units import Unit
from .blocks import names_block
from .model import NONE, VOLUME, WHOLE, Block, Part, Place, compact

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
    blocks: dict[str, Block]  # B<n> -> block


def choices(parts: Sequence[Part], blocks: Sequence[Block]) -> Choices:
    codes: dict[str, str] = {f"P{i}": p.key for i, p in enumerate(parts, 1)}
    volumes = list(dict.fromkeys(p.volume for p in parts if p.volume))
    codes |= {f"W{i}": VOLUME + v for i, v in enumerate(volumes, 1)}
    codes |= {"ALL": WHOLE, "NONE": NONE}
    return Choices(codes, {f"B{i}": b for i, b in enumerate(blocks, 1)})


def user_message(ch: Choices, parts: Sequence[Part], evidence: Sequence[tuple[str, Unit]], *, first_words: Mapping[str, str],
                 doc_labels: Mapping[int, str]) -> str:
    by_key = {p.key: p for p in parts}
    lines = ["PLACES"]
    for code, target in ch.codes.items():
        p = by_key.get(target)
        if p is not None:
            limit = f" ({p.limit})" if p.limit else ""
            crit = f"; scored under {', '.join(p.criteria)}" if p.criteria else ""
            lines.append(f"{code}: {p.key}: {p.title}{limit}{crit}")
        elif target.startswith(VOLUME):
            lines.append(f"{code}: the whole of {target.removeprefix(VOLUME)}")
        elif target == WHOLE:
            lines.append(f"{code}: the whole proposal")
        else:
            lines.append(f"{code}: no part of the proposal")
    lines += ["", "BLOCKS"]
    for code, b in ch.blocks.items():
        lines.append(f"{code}: {doc_labels.get(b.doc_no, b.doc_no)} | {b.label} ({b.kind}): {first_words.get(b.key, '')}")
    lines += ["", "TEXT"] + [f"[{uid}] {u.text}" for uid, u in evidence]
    return "\n".join(lines)


def cites_place(unit_text: str, block: Block, targets: Sequence[str], *, parts: Mapping[str, Part]) -> bool:
    """Whether a unit names the block, or one of the parts it is placed in."""
    if names_block(block.label, unit_text):
        return True
    body = compact(unit_text)
    for t in targets:
        p = parts.get(t)
        if p is not None and (compact(p.title) in body or compact(p.label) in body):
            return True
        if t.startswith(VOLUME) and compact(t.removeprefix(VOLUME)) in body:
            return True
    return False


def _place(m: re.Match[str], ch: Choices, *, parts: Mapping[str, Part], evidence: Mapping[str, Unit],
           problems: list[str]) -> tuple[Block, Place] | None:
    """One answer line: its block and place, or None (written to problems) when it names no block or no known place."""
    block = ch.blocks.get(f"B{m.group(1)}")
    codes = [c.strip().upper() for c in re.split(r"[;,]", m.group(2)) if c.strip()]
    targets = [ch.codes[c] for c in codes if c in ch.codes]
    if len(targets) < len(codes) or block is None:
        problems.append(f"unknown code: {m.group(0).strip()}")
    if block is None or not targets:
        return None
    if NONE in targets:
        targets = [NONE]
    found = _UNIT.search(m.group(3))
    cite = found.group(1).lower() if found else ""
    if cite and cite in evidence and cites_place(evidence[cite].text, block, targets, parts=parts):
        return block, Place(tuple(targets), "cited", cite)
    return block, Place(tuple(targets), "suggested", "", f"{cite} does not say so" if cite else "")


def parse(raw: str, ch: Choices, *, parts: Sequence[Part], evidence: Mapping[str, Unit]) -> tuple[dict[str, Place], list[str]]:
    """Each block's proposed place, keyed by block key, and the lines that could not be used."""
    by_key = {p.key: p for p in parts}
    out: dict[str, Place] = {}
    problems: list[str] = []
    for line in (raw or "").splitlines():
        m = _LINE.match(line.strip().strip("`"))
        if m is None:
            if line.strip():
                problems.append(f"unreadable: {line.strip()}")
            continue
        got = _place(m, ch, parts=by_key, evidence=evidence, problems=problems)
        if got is not None:
            out[got[0].key] = got[1]
    return out, problems
