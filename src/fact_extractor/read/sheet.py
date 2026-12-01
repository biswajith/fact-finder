"""Sheets (.csv, .xlsx): one sheet is one page. Its header is the first row nearly as wide as the table; the title and
fill-in lines above it are sentences."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

from openpyxl import load_workbook

from ..domain.units import SourceUnit
from .split import table_row_text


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


def _sheet_rows(data: bytes, name: str) -> list[tuple[str, list[list[str]]]]:
    if name.lower().endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            return [(ws.title, [[_cell(c) for c in row] for row in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
        finally:
            wb.close()
    text = data.decode("utf-8-sig", errors="replace")
    return [("1", [[_cell(c) for c in row] for row in csv.reader(io.StringIO(text))])]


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


def _sheet_units(title: str, rows: list[list[str]], first_page: int) -> tuple[list[SourceUnit], int]:
    """The units of one sheet, and the page number it ended on."""
    out: list[SourceUnit] = []
    at = _header_row(rows)
    header = rows[at] if at is not None else []
    page = first_page + 1
    for r, row in enumerate(rows, start=1):
        filled = [c for c in row if c]
        if not filled or r - 1 == at:
            continue
        key = f"s{page}r{r}"
        if len(filled) == 1 or at is None or r - 1 < at:
            out.append(SourceUnit(key, " ".join(filled), "sentence", page, title, ""))
        else:
            out.append(SourceUnit(key, table_row_text(header, row), "table_row", page, title, ""))
    return out, page if out else first_page


def cut_sheet(data: bytes, name: str) -> list[SourceUnit]:
    """A `.csv` or `.xlsx`. One sheet is one page. Each row below the header with two values or more is one table row
    (`header: value | ...`, blank cells left out). A row with one value, and every row above the header, is a
    sentence (a title, an instruction, a fill-in line)."""
    out: list[SourceUnit] = []
    page = 0
    for title, rows in _sheet_rows(data, name):
        units, page = _sheet_units(title, rows, page)
        out += units
    return out
