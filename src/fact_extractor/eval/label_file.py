"""The unit label file: the yardstick for precision and recall (docs/unit-labels.md).

One tab-separated file per document, committed to git (`evals/labels/<doc>.tsv`). Lines that start with `#` before the header
are metadata (`# key: value`); then one line per sampled unit, in document order:

    unit_id  page  text  reference  second  unsure  human  note

- `reference`: the code(s) of the hand-written reference lists (`poc/gold`) for a fact whose main (first) unit this is. Empty
  when no reference fact has it as its main unit; that is NOT "no point", the lists only hold positives.
- `second`: the label a second annotator model gave the unit, who never saw the extractor's labels. `unsure` is `1` when it said
  it was not sure.
- `human`: the label a person gave. Empty until a person fills it. Only this column makes a unit "reviewed".
- `note`: free text.

The extractor's own label is never stored here: this file is the yardstick, the extractor is what is measured.

A label cell is `-` (the unit states no point), `=` (it only continues the point of the unit before) or one or more category
codes joined by `/`: the first is the main one, any of them counts as right (`C/R`: either is accepted). `+` and `,` read as `/`.
A cell holds no text and no tab; the unit text has its tabs and line breaks turned into spaces.

The sample is drawn at random with a fixed seed over ALL units of the document, so it is not chosen by the extractor's answer
and precision and recall measured on it are unbiased. The same document, size and seed give the same units.
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..playbooks.definitions import PRECEDENCE
from .score import Item

COLUMNS = ("unit_id", "page", "text", "reference", "second", "unsure", "human", "note")
NONE, CONTINUES = "-", "="
DEFAULT_SAMPLE = 150
DEFAULT_SEED = 1
_SPLIT = re.compile(r"[/+,]")


class LabelFileError(ValueError):
    """The label file or a sheet is wrong."""


@dataclass(frozen=True)
class Row:
    unit_id: str
    page: str
    text: str
    reference: str = ""
    second: str = ""
    unsure: str = ""
    human: str = ""
    note: str = ""

    def cells(self) -> list[str]:
        return [self.unit_id, self.page, self.text, self.reference, self.second, self.unsure, self.human, self.note]


@dataclass
class LabelFile:
    meta: dict[str, str] = field(default_factory=dict)
    rows: list[Row] = field(default_factory=list)


def tokens(cell: str) -> tuple[str, ...]:
    """The codes of a label cell, main first; empty for an empty cell."""
    return tuple(t for t in (x.strip().upper() for x in _SPLIT.split(cell)) if t)


def clean_cell(cell: str, allowed: Sequence[str]) -> str:
    """A label cell in its stored form (`C/R`), or LabelFileError when it holds anything but the allowed codes, `-` and `=`."""
    parts = tokens(cell)
    bad = [p for p in parts if p not in (*allowed, NONE, CONTINUES)]
    if bad or (len(parts) > 1 and (NONE in parts or CONTINUES in parts)):
        raise LabelFileError(f"{cell!r} is not a label: use {', '.join(allowed)}, - or =, several codes joined by /")
    return "/".join(parts)


def flat(text: str) -> str:
    """Text for a cell: no tabs and no line breaks."""
    return " ".join(text.split())


# --- reading and writing --------------------------------------------------------------------


def write(path: str | Path, file: LabelFile) -> None:
    lines = [f"# {k}: {flat(v)}" for k, v in file.meta.items()]
    lines.append("\t".join(COLUMNS))
    lines += ["\t".join(flat(c) for c in r.cells()) for r in file.rows]
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _meta_line(line: str) -> tuple[str, str]:
    key, _, value = line[1:].strip().partition(":")
    return key.strip(), value.strip()


def _row(line: str, number: int) -> Row:
    cells = line.split("\t")
    if len(cells) != len(COLUMNS):
        raise LabelFileError(f"line {number}: {len(cells)} columns, expected {len(COLUMNS)}")
    return Row(*cells)


def read(path: str | Path) -> LabelFile:
    out = LabelFile()
    header = False
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not header and line.startswith("#"):
            k, v = _meta_line(line)
            out.meta[k] = v
        elif not header:
            if tuple(line.split("\t")) != COLUMNS:
                raise LabelFileError(f"line {number}: the header must be {' '.join(COLUMNS)}")
            header = True
        elif line.strip():
            out.rows.append(_row(line, number))
    if not header:
        raise LabelFileError("no header line")
    return out


# --- the sample -----------------------------------------------------------------------------


def sample_ids(unit_ids: Sequence[str], *, n: int = DEFAULT_SAMPLE, seed: int = DEFAULT_SEED, doc_id: str = "") -> list[str]:
    """`n` of the unit IDs drawn at random over all of them (all of them when there are fewer), in document order.
    Deterministic for the same IDs, `n`, `seed` and `doc_id`."""
    ids = list(unit_ids)
    if n >= len(ids):
        return ids
    chosen = set(random.Random(f"{seed}:{doc_id}").sample(ids, n))
    return [u for u in ids if u in chosen]


# --- the reference lists --------------------------------------------------------------------


def _order(code: str) -> int:
    return PRECEDENCE.index(code) if code in PRECEDENCE else len(PRECEDENCE)


def reference_cells(items: Sequence[Item]) -> tuple[dict[str, str], dict[str, str]]:
    """(main, supporting): the label cell of each unit that is the first ID of a reference fact, and, for a unit that is cited only
    after the first ID, the codes of the facts that cite it. A contradiction (Q) is no unit label and is left out; the codes of one
    fact and its alternates are joined, the codes of several facts on one unit too, by precedence."""
    main: dict[str, set[str]] = {}
    support: dict[str, set[str]] = {}
    for it in items:
        if it.category == "Q" or not it.ids:
            continue
        main.setdefault(it.ids[0], set()).update([it.category, *it.alt])
        for uid in it.ids[1:]:
            support.setdefault(uid, set()).add(it.category)
    cell = {u: "/".join(sorted(c, key=lambda x: (_order(x), x))) for u, c in main.items()}
    note = {u: "/".join(sorted(c, key=lambda x: (_order(x), x))) for u, c in support.items() if u not in main}
    return cell, note


@dataclass(frozen=True)
class SampledUnit:
    unit_id: str
    page: str
    text: str


def new_file(units: Sequence[SampledUnit], items: Sequence[Item], meta: Mapping[str, str]) -> LabelFile:
    """A label file for the sampled units with `reference` filled from the reference lists; nothing else is filled."""
    cell, support = reference_cells(items)
    rows = [Row(u.unit_id, u.page, flat(u.text), cell.get(u.unit_id, ""),
                note=f"cited in the reference only as support of a {support[u.unit_id]} fact" if u.unit_id in support else "")
            for u in units]
    return LabelFile(dict(meta), rows)


# --- merging a filled sheet -----------------------------------------------------------------


def merge(file: LabelFile, sheet: LabelFile, codes: Sequence[str]) -> tuple[LabelFile, int]:
    """The file with the `human` and `note` cells of the sheet's rows put in, and how many rows got a `human` label.
    A sheet row with an empty `human` changes nothing; an ID the file does not have, or a cell that is no label, is refused."""
    known = {r.unit_id for r in file.rows}
    if unknown := [r.unit_id for r in sheet.rows if r.unit_id not in known]:
        raise LabelFileError(f"the sheet has units the label file does not: {', '.join(unknown[:5])}")
    given = {r.unit_id: r for r in sheet.rows if r.human.strip()}
    rows, merged = [], 0
    for r in file.rows:
        s = given.get(r.unit_id)
        if s is None:
            rows.append(r)
            continue
        merged += 1
        rows.append(replace(r, human=clean_cell(s.human, codes), note=s.note or r.note))
    return LabelFile(dict(file.meta), rows), merged
