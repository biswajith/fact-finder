"""Sheets (.csv, .xlsx): one sheet is one page. Its header is the first row nearly as wide as the table; the title and
fill-in lines above it are sentences. A workbook's workings (formulas, input rules, shading, protection) are read by
`workbook.py`: a formula cell reads `(calculated)`, an empty shaded cell in a sentence reads `(empty cell shaded
yellow)`, and the statements of how the workbook works are sentences on one page after the last sheet (DECISIONS 1.17)."""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook

from ..domain.units import SourceUnit
from .split import table_row_text
from .workbook import Layout, Pos, SheetWorkings, read_workings, statements

CALCULATED = "(calculated)"


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value).split())


@dataclass(frozen=True)
class _Sheet:
    """One sheet as read: its values decide the header and each row's kind; `shown` is what a unit says (a formula cell
    is `(calculated)`); `marks` are the empty shaded cells a sentence shows in place."""

    title: str
    values: list[list[str]]
    shown: list[list[str]]
    marks: Mapping[Pos, str] = field(default_factory=dict)


def _xlsx_values(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """Each sheet's cached values as text (read-only; row r, column c at [r-1][c-1])."""
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    try:
        return [(ws.title, [[_cell(c) for c in row] for row in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    finally:
        wb.close()


HEADER_SHARE = 0.75  # a header names nearly every column; a title or a fill-in line above it fills one or two cells


def _header_row(rows: list[list[str]]) -> int | None:
    """The index of the header: the first row with two values or more that fills at least `HEADER_SHARE` of the widest
    row. None when no row does (a sheet of notes, one value a row)."""
    width = max((sum(1 for c in row if c) for row in rows), default=0)
    for i, row in enumerate(rows):
        filled = sum(1 for c in row if c)
        if filled >= 2 and filled >= HEADER_SHARE * width:
            return i
    return None


def _layout(title: str, values: list[list[str]]) -> Layout:
    """The header row and the data rows (each read as a table row) of a sheet, 1-based, for `workbook.py`."""
    at = _header_row(values)
    if at is None:
        return Layout(title, values, 0, ())
    data = tuple(r for r, row in enumerate(values, start=1) if r - 1 > at and sum(1 for c in row if c) >= 2)
    return Layout(title, values, at + 1, data)


def _calculated(value: str) -> str:
    """A formula cell's text: `(calculated)`, kept after its cached value when that is neither empty nor zero."""
    return CALCULATED if value in ("", "0") else f"{value} {CALCULATED}"


def _banded(values: list[str], shades: Mapping[int, str]) -> bool:
    """A band or heading row: at most one value, every value shaded, and one colour across the row. Its shading
    says nothing about input."""
    filled = [c for c, v in enumerate(values, start=1) if v]
    return len(filled) <= 1 and all(c in shades for c in filled) and len(set(shades.values())) <= 1


def _marks(values: list[list[str]], shading: Mapping[Pos, str]) -> dict[Pos, str]:
    """`(empty cell shaded yellow)` (or `(empty cell shaded)` for a colour with no name) for each empty shaded cell
    of a row that is not a band."""
    by_row: dict[int, dict[int, str]] = {}
    for (r, c), shade in shading.items():
        if r <= len(values):
            by_row.setdefault(r, {})[c] = shade
    out: dict[Pos, str] = {}
    for r, shades in by_row.items():
        row = values[r - 1]
        if _banded(row, shades):
            continue
        out |= {(r, c): f"(empty cell shaded {s})" if s else "(empty cell shaded)"
                for c, s in shades.items() if not (c <= len(row) and row[c - 1])}
    return out


def _sheet(title: str, values: list[list[str]], work: SheetWorkings | None) -> _Sheet:
    if work is None:
        return _Sheet(title, values, values)
    shown = [list(row) for row in values]
    for r, c in work.formulas:
        if r <= len(shown) and c <= len(shown[r - 1]):
            shown[r - 1][c - 1] = _calculated(values[r - 1][c - 1])
    return _Sheet(title, values, shown, _marks(values, work.shading))


def _read(data: bytes, name: str) -> tuple[list[_Sheet], list[tuple[str, str]]]:
    """The sheets of a file, and a workbook's statements of how it works (`(sheet title, text)`)."""
    if not name.lower().endswith(".xlsx"):
        text = data.decode("utf-8-sig", errors="replace")
        values = [[_cell(c) for c in row] for row in csv.reader(io.StringIO(text))]
        return [_Sheet("1", values, values)], []
    grids = _xlsx_values(data)
    work = read_workings(data, dict(grids))
    sheets = [_sheet(title, values, work.sheets.get(title)) for title, values in grids]
    return sheets, statements({title: _layout(title, values) for title, values in grids}, work)


def _sentence(sheet: _Sheet, r: int) -> str:
    """A row read as a sentence: its cells in order, an empty shaded cell as its mark."""
    cells = {c: v for c, v in enumerate(sheet.shown[r - 1], start=1) if v}
    cells |= {c: m for (row, c), m in sheet.marks.items() if row == r}
    return " ".join(cells[c] for c in sorted(cells))


def _sheet_units(sheet: _Sheet, first_page: int) -> tuple[list[SourceUnit], int]:
    """The units of one sheet, and the page number it ended on."""
    out: list[SourceUnit] = []
    rows = sheet.values
    at = _header_row(rows)
    header = rows[at] if at is not None else []
    page = first_page + 1
    for r, row in enumerate(rows, start=1):
        filled = [c for c in row if c]
        if not filled or r - 1 == at:
            continue
        key = f"s{page}r{r}"
        if len(filled) == 1 or at is None or r - 1 < at:
            out.append(SourceUnit(key, _sentence(sheet, r), "sentence", page, sheet.title, ""))
        else:
            out.append(SourceUnit(key, table_row_text(header, sheet.shown[r - 1]), "table_row", page, sheet.title, ""))
    return out, page if out else first_page


def cut_sheet(data: bytes, name: str) -> list[SourceUnit]:
    """A `.csv` or `.xlsx`. One sheet is one page. Each row below the header with two values or more is one table row
    (`header: value | ...`, blank cells left out). A row with one value, and every row above the header, is a
    sentence (a title, an instruction, a fill-in line). A workbook's statements of how it works follow, one sentence
    each, on one more page (`page_label` the sheet a statement is about)."""
    out: list[SourceUnit] = []
    page = 0
    sheets, lines = _read(data, name)
    for sheet in sheets:
        units, page = _sheet_units(sheet, page)
        out += units
    out += [SourceUnit(f"w{i}", text, "sentence", page + 1, label, "") for i, (label, text) in enumerate(lines, start=1)]
    return out
