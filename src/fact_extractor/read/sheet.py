"""Sheets (.csv, .xlsx): one sheet is one page, its first non-empty row the header."""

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


def _sheet_units(title: str, rows: list[list[str]], first_page: int) -> tuple[list[SourceUnit], int]:
    """The units of one sheet, and the page number it ended on."""
    out: list[SourceUnit] = []
    page = first_page
    header: list[str] | None = None
    started = False
    for r, row in enumerate(rows, start=1):
        if not any(row):
            continue
        if header is None:
            header = row
            continue
        if not started:
            page += 1
            started = True
        filled = [c for c in row if c]
        key = f"s{page}r{r}"
        if len(filled) == 1:
            out.append(SourceUnit(key, filled[0], "sentence", page, title, ""))
        else:
            out.append(SourceUnit(key, table_row_text(header, row), "table_row", page, title, ""))
    return out, page


def cut_sheet(data: bytes, name: str) -> list[SourceUnit]:
    """A `.csv` or `.xlsx`. One sheet is one page, its first non-empty row the header. Each later
    row with a value is one table row (`header: value | ...`, blank cells left out); a row with
    one value only is a sentence (an instruction or a title)."""
    out: list[SourceUnit] = []
    page = 0
    for title, rows in _sheet_rows(data, name):
        units, page = _sheet_units(title, rows, page)
        out += units
    return out
