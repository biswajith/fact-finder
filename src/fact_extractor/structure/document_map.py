"""The map of one document: its sections (cut at headings), the lists and tables in them, and a plain line for each section.

Pure code over a reading's units in document order: no model, no file, the same answer every run. The chat and, later, the
tagging use it to know where a sentence sits.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.units import Unit
from .lists import ListBlock, lists_of
from .tables import Table, tables_of

_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?(?:\s+(.*))?$", re.S)


@dataclass(frozen=True)
class Section:
    """A part of a document, from a heading to the next one. `heading` is the heading unit's ID ("" for the units before the
    first heading, or of a document with none)."""

    heading: str
    number: str  # "3.17" from "3.17. Proposal Format"; "" when the heading has none
    title: str
    first_page: int
    last_page: int
    level: int  # the depth of the number ("3" is 1, "3.17" is 2); 1 for a heading with no number; 0 with no heading
    parent: str  # the heading ID of the section whose number this one extends; "" when none
    units: tuple[str, ...]  # the IDs of the units in it, the heading first
    lists: tuple[ListBlock, ...]
    description: str


@dataclass(frozen=True)
class DocumentMap:
    sections: tuple[Section, ...]
    tables: tuple[Table, ...]


def split_number(heading_text: str) -> tuple[str, str]:
    """The number and the title of a heading's text: `3.17. Proposal Format` gives ("3.17", "Proposal Format"); a heading
    with no number gives ("", text)."""
    text = heading_text.strip()
    m = _NUMBERED.match(text)
    if m is None or m.group(2) is None:
        return "", text
    return m.group(1), m.group(2).strip()


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def describe(sentences: int, lists: Sequence[ListBlock], tables: Sequence[Table]) -> str:
    """A short plain line for a section: `a list of 10 items`, `a table of 7 rows`, `4 sentences`, or several of them joined
    (`a list of 5 items, 3 sentences`). `sentences` counts the ones outside the items of a list."""
    parts = [f"a list of {_plural(len(b.items), 'item', 'items')}" for b in lists]
    parts += [f"a table of {_plural(len(t.rows), 'row', 'rows')}" for t in tables]
    if sentences:
        parts.append(_plural(sentences, "sentence", "sentences"))
    return ", ".join(parts) or "empty"


def _cut(units: Sequence[Unit]) -> list[list[Unit]]:
    """The units cut into runs, each led by its heading (the first run has none when text comes before the first heading)."""
    runs: list[list[Unit]] = []
    for u in units:
        if u.kind == "heading" or not runs:
            runs.append([])
        runs[-1].append(u)
    return runs


def _parent(number: str, earlier: dict[str, str]) -> str:
    """The heading ID of the closest earlier section whose number is a prefix of `number` (`3` for `3.17`)."""
    parts = number.split(".")
    for size in range(len(parts) - 1, 0, -1):
        found = earlier.get(".".join(parts[:size]))
        if found:
            return found
    return ""


def _section(run: Sequence[Unit], tables: Sequence[Table], numbers: dict[str, str]) -> Section:
    """The section of one run of units (see `_cut`); `numbers` holds the heading ID of each earlier numbered section."""
    head = run[0] if run[0].kind == "heading" else None
    heading = head.id if head is not None else ""
    number, title = split_number(head.text) if head is not None else ("", "")
    mine = lists_of(run)
    inside = {i.id for b in mine for i in b.items} | {x for b in mine for i in b.items for x in i.sentences}
    loose = sum(1 for u in run if u.kind == "sentence" and u.id not in inside)
    level = 0 if head is None else len(number.split(".")) if number else 1
    own = [t for t in tables if t.section == heading]
    return Section(heading, number, title, run[0].page, run[-1].page, level, _parent(number, numbers) if number else "",
                   tuple(u.id for u in run), mine, describe(loose, mine, own))


def build_map(units: Sequence[Unit]) -> DocumentMap:
    """The map of a document from its units (sentences, headings, list items, table rows, pictures, readings)."""
    runs = _cut(units)
    section_of: dict[str, str] = {u.id: run[0].id if run[0].kind == "heading" else "" for run in runs for u in run}
    tables = tables_of(units, section_of)
    numbers: dict[str, str] = {}
    sections: list[Section] = []
    for run in runs:
        section = _section(run, tables, numbers)
        sections.append(section)
        if section.number:
            numbers.setdefault(section.number, section.heading)
    return DocumentMap(tuple(sections), tables)
