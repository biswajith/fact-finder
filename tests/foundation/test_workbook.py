"""read/workbook.py: how a workbook works (formulas, input rules, shading, protection) is read by code and written as
`(workbook)` sentences on one page after the last sheet (DECISIONS 1.17). Every workbook here is made up and built in
memory."""

from __future__ import annotations

import io
import re
import zipfile

import pytest
from openpyxl import Workbook
from openpyxl.styles import Color, PatternFill, Protection
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from fact_extractor.read import files as read_files
from fact_extractor.read import read_bytes
from fact_extractor.read import workbook as wbk

YELLOW = PatternFill("solid", fgColor="FFF2A8")
GREY = PatternFill("solid", fgColor="E8E6E3")
DARK = PatternFill("solid", fgColor="5C1F0D")


def _save(wb: Workbook, cached: dict[tuple[str, str], str] | None = None) -> bytes:
    """The file's bytes; `cached` gives formula cells a cached value, as Excel would have stored (sheet file, cell)."""
    buf = io.BytesIO()
    wb.save(buf)
    if not cached:
        return buf.getvalue()
    src, out = zipfile.ZipFile(io.BytesIO(buf.getvalue())), io.BytesIO()
    with zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            for (part, cell), value in cached.items():
                if item.filename == f"xl/worksheets/{part}.xml":
                    data = re.sub(rf'(<c r="{cell}">(<f>[^<]*</f>))<v></v>'.encode(), rf"\1<v>{value}</v>".encode(), data)
            dst.writestr(item, data)
    return out.getvalue()


def _lines(data: bytes) -> list[str]:
    return [u.text for u in read_files.source_units(data, "form.xlsx") if u.key.startswith("w")]


def _price_sheet(ws: Worksheet) -> None:
    """A made-up price form: a title, a fill-in line, a header, a band, three lines priced by formula, a subtotal."""
    ws.title = "Price"
    ws.append(["Price form for the gardening contract"])
    ws.append(["Uplift (%):", None, None])
    ws["C2"].fill = YELLOW
    ws.append(["Line", "Item", "Qty", "Rate", "Year 1", "Year 2", "Notes"])
    for c in ws[3]:
        c.fill = DARK
    ws.append(["Lawns"])
    for c in ws[4][:7]:
        c.fill = GREY
    for r, (line, item, qty) in enumerate([("L-1", "Mowing", 40), ("L-2", "Edging", 12), ("L-3", "Leaf clearing", 6)],
                                          start=5):
        ws.append([line, item, qty, None, f"=C{r}*D{r}", f"=E{r}*(1+$C$2)", None])
        ws[f"D{r}"].fill = YELLOW
        ws[f"G{r}"].fill = YELLOW
    ws.append([None, "Subtotal", "per year", None, "=SUM(E5:E7)", "=SUM(F5:F7)"])


def test_a_formula_column_is_one_statement_and_a_subtotal_row_one_more() -> None:
    wb = Workbook()
    assert wb.active is not None
    _price_sheet(wb.active)
    assert _lines(_save(wb)) == [
        "(workbook) Price: Rate and Notes, rows L-1 to L-3: empty cells shaded yellow.",
        "(workbook) Price: Year 1, rows L-1 to L-3: calculated as Qty × Rate.",
        "(workbook) Price: Year 2, rows L-1 to L-3: calculated as Year 1 × (1 + Uplift (%)).",
        "(workbook) Price: Subtotal: Year 1 and Year 2 each calculated as SUM(rows L-1 to L-3).",
    ]


def test_formula_cells_read_calculated_and_shaded_cells_show_in_sentences_only() -> None:
    """A cached zero is `(calculated)`, any other cached value is kept before it; the header is still found from real
    values; a band and the header say nothing; an empty shaded cell shows in a sentence but not in a table row."""
    wb = Workbook()
    assert wb.active is not None
    _price_sheet(wb.active)
    data = _save(wb, {("sheet1", "E5"): "1200", ("sheet1", "F5"): "0"})
    units = read_bytes(data, "form.xlsx").units
    text = {u.id: u.text for u in units}
    assert text["p1.2"] == "Uplift (%): (empty cell shaded yellow)"
    assert text["p1.3"] == "Lawns"
    assert text["p1.t1r1"] == ("Line: L-1 | Item: Mowing | Qty: 40 | Year 1: 1200 (calculated) | Year 2: (calculated)")
    assert text["p1.t1r4"] == "Item: Subtotal | Qty: per year | Year 1: (calculated) | Year 2: (calculated)"
    assert all(u.page == 2 and u.page_label == "Price" and u.kind == "sentence" for u in units if u.id.startswith("p2."))


def test_a_legend_swatch_is_marked_in_its_sentence() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Fill in the form."])
    ws.append([None, "Yellow cells are for the supplier."])
    ws["A2"].fill = YELLOW
    assert [u.text for u in read_bytes(_save(wb), "a.xlsx").units] == [
        "Fill in the form.", "(empty cell shaded yellow) Yellow cells are for the supplier."]


def test_adding_the_statements_moves_no_unit() -> None:
    wb = Workbook()
    assert wb.active is not None
    _price_sheet(wb.active)
    data = _save(wb)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(wbk, "CELL_LIMIT", 0)
        mp.setattr(wbk, "load_workbook", lambda *a, **k: pytest.fail("a workbook over the limit is not loaded again"))
        plain = read_bytes(data, "form.xlsx").units
    full = read_bytes(data, "form.xlsx").units
    assert [u.id for u in plain if u.page == 1] == [u.id for u in full if u.page == 1]
    assert not any("(calculated)" in u.text or "shaded" in u.text for u in plain if u.page == 1)
    assert plain[-1].text == ("(workbook) How this workbook works (formulas, input rules, shading, protection) was not "
                              f"read: it has {7 * 8:,} cells, more than the limit of 0.")
    assert plain[-1].page == 2 and full[-1].page == 2


def _list_book() -> Workbook:
    """A requirements sheet whose answer columns take input by drop-down lists of every kind."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Reqs"
    ws.append(["Ref", "Need", "Answer", "Region", "Site", "Grade"])
    for r in ("R-1", "R-2"):
        ws.append([r, f"Need {r}", None, None, None, None])
    lists = wb.create_sheet("Lists")
    for i, v in enumerate(["North", "South", None, "East"], start=1):
        lists[f"A{i}"] = v
        lists[f"B{i}"] = f"Site {i}"
    for i in range(1, 61):
        lists[f"C{i}"] = f"G{i}"
    wb.defined_names["Sites"] = DefinedName("Sites", attr_text="Lists!$B$1:$B$2")
    rules = [DataValidation(type="list", formula1='"Yes,No,Partly"', prompt="Pick one", error="Not a choice"),
             DataValidation(type="list", formula1="Lists!$A$1:$A$4"), DataValidation(type="list", formula1="Sites"),
             DataValidation(type="list", formula1="'Lists'!$C$1:$C$60")]
    for rule, col in zip(rules, "CDEF"):
        ws.add_data_validation(rule)
        rule.add(f"{col}2:{col}3")
    return wb


def test_lists_typed_in_on_another_sheet_by_name_and_capped_at_fifty() -> None:
    lines = _lines(_save(_list_book()))
    fifty = ", ".join(f"G{i}" for i in range(1, 51))
    assert lines == [
        '(workbook) Reqs: Answer, rows R-1 and R-2: choose one of: Yes, No, Partly; the cell\'s note says "Pick one"; '
        'a wrong entry shows "Not a choice".',
        "(workbook) Reqs: Region, rows R-1 and R-2: choose one of: North, South, East.",
        "(workbook) Reqs: Site, rows R-1 and R-2: choose one of: Site 1, Site 2.",
        f"(workbook) Reqs: Grade, rows R-1 and R-2: choose one of: {fifty}, and 10 more.",
    ]


def test_a_list_given_by_a_formula_is_not_worked_out_and_bounds_are_said() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Bids"
    ws.append(["Ref", "Type", "Option", "Days", "Start"])
    ws.append(["B-1", "Goods", None, None, None])
    for rule, ref in ((DataValidation(type="list", formula1="INDIRECT($B2)"), "C2"),
                      (DataValidation(type="whole", operator="between", formula1="1", formula2="30"), "D2"),
                      (DataValidation(type="date", operator="greaterThanOrEqual", formula1="46023"), "E2")):
        ws.add_data_validation(rule)
        rule.add(ref)
    assert _lines(_save(wb)) == [
        "(workbook) Bids: Option, row B-1: choices given by the formula INDIRECT($B2), not read.",
        "(workbook) Bids: Days, row B-1: must be a whole number between 1 and 30.",
        "(workbook) Bids: Start, row B-1: must be a date at least 2026-01-01.",
    ]


def test_a_protected_sheet_with_and_without_open_cells() -> None:
    wb = Workbook()
    shut = wb.active
    assert shut is not None
    shut.title = "Volumes"
    shut.append(["Measure", "Value"])
    shut.append(["Sites", 14])
    shut.protection.sheet = True
    form = wb.create_sheet("Form")
    form.append(["Company name:", None])
    form.append(["Item", "Qty", "Price"])
    form.append(["Pump", 2, None])
    form.protection.sheet = True
    for ref in ("B1", "C3"):
        form[ref].protection = Protection(locked=False)
    assert _lines(_save(wb)) == [
        "(workbook) Volumes: the sheet is protected; none of its cells can be changed.",
        "(workbook) Form: the sheet is protected; only the cells said below to be open for input can be changed.",
        "(workbook) Form: Company name: open for input.",
        "(workbook) Form: Price, row Pump: open for input.",
    ]


def test_a_theme_colour_is_shaded_with_no_name_and_white_is_no_shading() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Ref", "Answer", "Note"])
    ws.append(["Q-1", "Yes", None])
    ws["B2"].fill = PatternFill("solid", fgColor=Color(theme=4, tint=0.6))
    ws["C2"].fill = PatternFill("solid", fgColor="FFFFFF")
    ws.append(["Sign here:", None])
    ws["B3"].fill = PatternFill("solid", fgColor=Color(theme=7))
    assert _lines(_save(wb)) == ["(workbook) Sheet: Answer, row Q-1: shaded."]
    assert [u.text for u in read_bytes(_save(wb), "a.xlsx").units][1] == "Sign here: (empty cell shaded)"


def test_a_reference_to_another_sheet_names_that_sheet() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Cost"
    ws.append(["Role", "Days", "Cost"])
    ws.append(["Gardener", 20, "=B2*Rates!$B$3"])
    rates = wb.create_sheet("Rates")
    rates.append(["Rates for 2027"])
    rates.append([None])
    rates.append(["Day rate (USD):", 300])
    assert _lines(_save(wb)) == ["(workbook) Cost: Cost, row Gardener: calculated as Days × Day rate (USD) on Rates."]


def test_at_most_two_hundred_statements() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Notes"
    for r in range(1, 206):
        ws.append([f"Figure {r}:", f"={r}+1"])
    lines = _lines(_save(wb))
    assert len(lines) == wbk.MAX_STATEMENTS == 200
    assert lines[0] == "(workbook) Notes: Figure 1: calculated as 1 + 1."
    assert lines[-1] == "(workbook) 6 more statements about how this workbook works were left out (limit 200)."


def test_colours_are_named_from_the_fixed_table() -> None:
    assert [wbk.colour_name(c) for c in ("FFF2A8", "E8E6E3", "5C1F0D", "FFFFFF", "000000", "C6EFCE", "FF0000")] == [
        "yellow", "grey", "brown", "white", "black", "green", "red"]
    assert wbk.shade_of(PatternFill("solid", fgColor=Color(indexed=13))) == "yellow"
    assert wbk.shade_of(PatternFill("gray125", fgColor="FFFF00")) is None


def test_a_long_first_value_names_rows_by_sheet_row_number() -> None:
    sheet = wbk.Layout("S", [["Ref", "Need"], ["A very long requirement text that is more than forty characters", "x"],
                             ["Short", "y"]], 1, (2, 3))
    assert wbk.rows_words(sheet, [2, 3]) == "sheet rows 2 and 3"
    assert wbk.rows_words(sheet, [3]) == "row Short"


def test_the_header_is_found_from_real_values_not_from_calculated_cells() -> None:
    """A fill-in line of formulas never calculated (no cached values) above the table is not taken for the header."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Totals:", "=1", "=2", "=3"])
    ws.append(["Ref", "Item", "Qty", "Price"])
    ws.append(["P-1", "Hose", 3, 9])
    units = read_bytes(_save(wb), "a.xlsx").units
    assert [(u.kind, u.text) for u in units if u.page == 1] == [
        ("sentence", "Totals: (calculated) (calculated) (calculated)"),
        ("table_row", "Ref: P-1 | Item: Hose | Qty: 3 | Price: 9")]
