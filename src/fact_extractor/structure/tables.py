"""Tables of a document: the `table_row` units grouped by page and table number, a table that goes on at the top of the next
page joined to the one before.

Pure code over units: no model, no file. A row reads `Label: value | Label: value`; the labels of its first row are the table's
columns.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.units import UNIT_ID, Unit

_LABEL = re.compile(r"^([^:|]{1,60}):(?:\s|$)")


@dataclass(frozen=True)
class Table:
    """A table: the section it starts in (its heading unit ID, "" before the first heading), its rows in order and its column
    labels."""

    section: str
    rows: tuple[str, ...]
    columns: tuple[str, ...]


def columns_of(row_text: str) -> tuple[str, ...]:
    """The labels of a row's cells; a cell with no `Label:` has an empty one."""
    return tuple(m.group(1).strip() if (m := _LABEL.match(cell.strip())) else "" for cell in row_text.split(" | "))


def _position(uid: str) -> tuple[int, int]:
    m = UNIT_ID.match(uid)
    return (int(m["page"]), int(m["table"])) if m is not None and m["table"] else (0, 0)


def _widest(rows: Sequence[Unit]) -> tuple[str, ...]:
    """The column labels of a table: those of its row with the most cells (a row may leave its last cells out)."""
    return max((columns_of(r.text) for r in rows), key=len)


def _continues(before: tuple[str, ...], first_row: tuple[str, ...]) -> bool:
    """Whether a table whose first row has these labels goes on from one with these columns: the same labels, one list
    being the start of the other, and every label named."""
    short, long = sorted((before, first_row), key=len)
    return all(before) and all(first_row) and long[:len(short)] == short


def tables_of(units: Sequence[Unit], section_of: dict[str, str]) -> tuple[Table, ...]:
    """The tables of a document. `section_of` gives the section (heading unit ID) each unit sits in. A table that is the first
    of its page and goes on from the last of the page before is one table with it."""
    groups: dict[tuple[int, int], list[Unit]] = {}
    for u in units:
        if u.kind == "table_row" and _position(u.id) != (0, 0):
            groups.setdefault(_position(u.id), []).append(u)
    out: list[Table] = []
    previous: tuple[int, int] | None = None
    first_of_page: dict[int, int] = {}
    for page, number in groups:
        first_of_page.setdefault(page, number)
    for (page, number), rows in groups.items():
        first = columns_of(rows[0].text)
        goes_on = (out and previous is not None and previous[0] == page - 1 and first_of_page[page] == number
                   and _continues(out[-1].columns, first))
        if goes_on:
            before = out.pop()
            out.append(Table(before.section, before.rows + tuple(r.id for r in rows), max(before.columns, _widest(rows), key=len)))
        else:
            out.append(Table(section_of[rows[0].id], tuple(r.id for r in rows), _widest(rows)))
        previous = (page, number)
    return tuple(out)
