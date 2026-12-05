"""A whole table from its row units (DECISIONS 1.16): its rows joined over page breaks, its header and cells rebuilt from
each row's "Header: value | ..." text (`read.split.table_row_text`), and its "Table ..." caption.

Pure functions over units: the API shows tables with them, and a chat write-up recomputes a comparison from them.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from .units import Unit

MAX_TABLE_ROWS = 200
_CAPTION = re.compile(r"^table\s+\S+", re.I)


@dataclass(frozen=True)
class WholeTable:
    caption: str
    header: list[str]
    rows: list[Unit]
    cells: list[list[str]]  # one list a row, in header order ("" where the row has no such cell)

    @property
    def pages(self) -> list[int]:
        return sorted({r.page for r in self.rows})


def pairs(row_text: str) -> list[tuple[str, str]]:
    """A table row's cells as (header, value), as `read.split.table_row_text` wrote them."""
    out = []
    for part in row_text.split(" | "):
        name, sep, value = part.partition(": ")
        out.append((name, value) if sep else ("", part))
    return out


def _joins(a: Unit, b: Unit) -> bool:
    """Whether row `b`, right after row `a`, is in the same table: the same table ID, or the first row of a table on the
    next page that starts with the same column (a table continued over a page break)."""
    if a.kind != "table_row" or b.kind != "table_row":
        return False
    if a.id.rsplit("r", 1)[0] == b.id.rsplit("r", 1)[0]:
        return True
    first_a, first_b = pairs(a.text)[0][0], pairs(b.text)[0][0]
    return b.page == a.page + 1 and b.id.endswith("r1") and bool(first_b) and first_a == first_b


def table_around(units: Sequence[Unit], uid: str) -> list[Unit]:
    """The rows of the table the row `uid` is in, joined over page breaks; pictures between rows are skipped.
    ValueError when `uid` is not a table row of `units`."""
    seq = [u for u in units if u.kind not in ("picture", "reading")]
    i = next((k for k, u in enumerate(seq) if u.id == uid), None)
    if i is None or seq[i].kind != "table_row":
        raise ValueError(f"{uid} is not a table row")
    start = end = i
    while start > 0 and _joins(seq[start - 1], seq[start]):
        start -= 1
    while end + 1 < len(seq) and _joins(seq[end], seq[end + 1]):
        end += 1
    return seq[start:end + 1][:MAX_TABLE_ROWS]


def _caption(units: Sequence[Unit], first: Unit) -> str:
    """The "Table 2: ..." line just before the table, when there is one (at most 4 units before it)."""
    i = next(k for k, u in enumerate(units) if u.id == first.id)
    found = next((u.text for u in reversed(units[max(0, i - 4):i]) if _CAPTION.match(u.text)), "")
    return found if len(found) <= 90 else found[:89].rstrip() + "…"


def whole_table(units: Sequence[Unit], uid: str) -> WholeTable:
    """The whole table the row `uid` is in. ValueError when it is not a table row."""
    rows = table_around(units, uid)
    header: list[str] = []
    for r in rows:
        header.extend(name for name, _ in pairs(r.text) if name not in header)
    cells = [[dict(pairs(r.text)).get(h, "") for h in header] for r in rows]
    return WholeTable(_caption(units, rows[0]), header, rows, cells)
