"""How a workbook works, read by code (DECISIONS 1.17): its formulas, its input rules (drop-down lists and other
validations), the shading of its cells and its protection.

`read_workings` gathers these as plain records from a full load of the file (a read-only load has no validations and
no protection). `statements` writes them as sentences that each start `(workbook) <sheet>:`; `sheet.py` puts them on
one page after the last sheet, so no unit of the sheets moves. Every rule here is a fixed rule that a port (Apache POI)
repeats exactly: nothing is a judgement, and what a colour or a rule means is left to the model.

Positions are `(row, column)`, both 1-based as in the sheet. A sheet's "data rows" are the rows `sheet.py` reads as
table rows (below the header, two values or more); "values" are the cells' cached values as text."""

from __future__ import annotations

import io
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from openpyxl import load_workbook
from openpyxl.formula.tokenizer import Token, Tokenizer, TokenizerError
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.utils.cell import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.worksheet.cell_range import CellRange
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from ..domain.units import WORKBOOK_TEXT

Pos = tuple[int, int]

CELL_LIMIT = 200_000  # a workbook with more cells (rows x widest row, all sheets) is read for its words only
MAX_STATEMENTS = 200  # statements a workbook; past it the last one says how many were left out
MAX_RUNS = 10  # runs of rows named in one statement; past it "and N more runs of rows"
MAX_CHOICES = 50  # choices of a list named; past it "and N more"
MAX_ROW_NAME = 40  # a statement names rows by their first value when every one is this short, else by sheet row number

# --- colours ----------------------------------------------------------------------------------------------------------

# A colour is "neutral" when its three channels (0-255) differ by at most this much: it is white when every channel is
# at least NEUTRAL_WHITE, black when none is above NEUTRAL_BLACK, and grey otherwise. White is no shading at all.
NEUTRAL_SPREAD = 12
NEUTRAL_WHITE = 0xF8
NEUTRAL_BLACK = 0x40

# Any other colour takes the name of the nearest entry here: the smallest sum of squared differences of red, green and
# blue; on a tie the entry listed first. Several entries share a name, so a pale tint is named by its hue.
COLOURS: tuple[tuple[str, str], ...] = (
    ("red", "FF0000"), ("red", "C00000"), ("red", "FF7C80"),
    ("pink", "FFC7CE"), ("pink", "FF99CC"),
    ("orange", "FFC000"), ("orange", "ED7D31"), ("orange", "F4B084"), ("orange", "F8CBAD"), ("orange", "FCE4D6"),
    ("yellow", "FFFF00"), ("yellow", "FFFF99"), ("yellow", "FFEB9C"), ("yellow", "FFF2CC"),
    ("green", "00B050"), ("green", "92D050"), ("green", "A9D08E"), ("green", "C6EFCE"), ("green", "E2EFDA"),
    ("green", "006100"),
    ("blue", "0070C0"), ("blue", "00B0F0"), ("blue", "4472C4"), ("blue", "9BC2E6"), ("blue", "BDD7EE"),
    ("blue", "DDEBF7"), ("blue", "002060"),
    ("purple", "7030A0"), ("purple", "B4A7D6"), ("purple", "E4DFEC"),
    ("brown", "843C0C"), ("brown", "974706"),
)


def colour_name(rgb: str) -> str:
    """The name of a colour given as six hex digits `RRGGBB`: white, black or grey for a neutral colour, else the name
    of the nearest entry of COLOURS."""
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    if max(r, g, b) - min(r, g, b) <= NEUTRAL_SPREAD:
        if min(r, g, b) >= NEUTRAL_WHITE:
            return "white"
        return "black" if max(r, g, b) <= NEUTRAL_BLACK else "grey"

    def distance(entry: tuple[str, str]) -> int:
        e = entry[1]
        return (r - int(e[0:2], 16)) ** 2 + (g - int(e[2:4], 16)) ** 2 + (b - int(e[4:6], 16)) ** 2

    return min(COLOURS, key=distance)[0]  # min keeps the first of equal distances


def shade_of(fill: object) -> str | None:
    """A cell's shading. Only a solid fill shades. Its foreground colour, as RGB (the last six hex digits) or as an index
    of the standard 64-colour palette (`COLOR_INDEX`, the same as POI's default `IndexedColors`), is named by
    `colour_name`; white is None (not shaded). A theme colour, or an index past the palette, is "" (shaded, no name):
    its value depends on the file's theme, which this reader does not resolve."""
    if getattr(fill, "fill_type", None) != "solid":
        return None
    colour = getattr(fill, "fgColor", None)
    kind = getattr(colour, "type", None)
    rgb = getattr(colour, "rgb", None) if kind == "rgb" else None
    index = getattr(colour, "indexed", None) if kind == "indexed" else None
    if isinstance(index, int) and 0 <= index < len(COLOR_INDEX):
        rgb = COLOR_INDEX[index]
    if not isinstance(rgb, str) or not re.fullmatch(r"[0-9A-Fa-f]{6,8}", rgb):
        return ""
    name = colour_name(rgb[-6:].upper())
    return None if name == "white" else name


# --- records ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SheetWorkings:
    """What code reads of how one sheet works."""

    formulas: Mapping[Pos, str] = field(default_factory=dict)  # the formula as written, without its "="
    rules: Mapping[Pos, str] = field(default_factory=dict)  # the input rule in words ("choose one of: Yes, No")
    shading: Mapping[Pos, str] = field(default_factory=dict)  # a cell with no formula: its shade_of, never None
    protected: bool = False
    open_cells: frozenset[Pos] = frozenset()  # unlocked cells; only read when the sheet is protected


@dataclass(frozen=True)
class Workings:
    """What code reads of how a workbook works. When it has more than CELL_LIMIT cells, nothing is read but the count."""

    cells: int
    sheets: Mapping[str, SheetWorkings] = field(default_factory=dict)
    structure_locked: bool = False

    @property
    def too_big(self) -> bool:
        return self.cells > CELL_LIMIT


@dataclass(frozen=True)
class Layout:
    """How `sheet.py` reads one sheet: its values, its header row (0 when none) and its data rows."""

    title: str
    values: Sequence[Sequence[str]]
    header_row: int
    data_rows: tuple[int, ...]  # ascending

    def value(self, row: int, col: int) -> str:
        if 1 <= row <= len(self.values) and 1 <= col <= len(self.values[row - 1]):
            return self.values[row - 1][col - 1]
        return ""

    def column_name(self, col: int) -> str:
        """The header of a column, or `column F` when it has none."""
        return self.value(self.header_row, col) or f"column {get_column_letter(col)}"

    def row_name(self, row: int) -> str:
        """The first value of a row (a data row's ID, such as `B-1`)."""
        return next((v for v in self.values[row - 1] if v), "") if 1 <= row <= len(self.values) else ""

    def label(self, row: int, col: int) -> str:
        """The nearest value left of a cell in its row, without a trailing colon; "" when there is none."""
        left = [self.value(row, c) for c in range(1, col)]
        return next((v.rstrip().rstrip(":").rstrip() for v in reversed(left) if v), "")


# --- reading ----------------------------------------------------------------------------------------------------------


def read_workings(data: bytes, grids: Mapping[str, Sequence[Sequence[str]]]) -> Workings:
    """Read how a workbook works. `grids` are its sheets' values by title (from the read-only pass); they size the
    workbook and give the values of a list that points at cells. A workbook over CELL_LIMIT cells is not loaded again."""
    cells = sum(len(g) * max((len(r) for r in g), default=0) for g in grids.values())
    if cells > CELL_LIMIT:
        return Workings(cells)
    wb = load_workbook(io.BytesIO(data), read_only=False, data_only=False, keep_links=False)
    try:
        book_names = _names(wb.defined_names)
        sheets = {ws.title: _sheet_workings(ws, grids, {**book_names, **_names(ws.defined_names)})
                  for ws in wb.worksheets}
        locked = bool(wb.security is not None and wb.security.lockStructure)
    finally:
        wb.close()
    return Workings(cells, sheets, locked)


def _names(defined: object) -> dict[str, list[tuple[str, str]]]:
    """Defined names to the ranges they point at, `(sheet, range)`; a name that points at no range is left out."""
    out: dict[str, list[tuple[str, str]]] = {}
    for name, dn in getattr(defined, "items", lambda: [])():
        try:
            out[name] = list(dn.destinations)
        except (AttributeError, ValueError):
            continue
    return out


def _sheet_workings(ws: Worksheet, grids: Mapping[str, Sequence[Sequence[str]]],
                    names: Mapping[str, list[tuple[str, str]]]) -> SheetWorkings:
    """Formulas, shading and unlocked cells of one sheet, within the cells its values cover; then its input rules."""
    grid = grids.get(ws.title, [])
    height, width = len(grid), max((len(r) for r in grid), default=0)
    protected = bool(ws.protection.sheet)
    formulas: dict[Pos, str] = {}
    shading: dict[Pos, str] = {}
    open_cells: set[Pos] = set()
    rows = ws.iter_rows(min_row=1, min_col=1, max_row=height, max_col=width) if height and width else ()
    for r, row in enumerate(rows, start=1):
        for col, c in enumerate(row, start=1):
            pos = (r, col)
            if c.data_type == "f":
                formulas[pos] = _formula_text(c.value)
            elif (shade := shade_of(c.fill)) is not None:
                shading[pos] = shade
            if protected and c.protection.locked is False:
                open_cells.add(pos)
    look = _Look(ws.title, grids, names)
    rules = _rules(ws.data_validations.dataValidation, look, (height, width))
    return SheetWorkings(formulas, rules, shading, protected, frozenset(open_cells))


def _formula_text(value: object) -> str:
    """A formula as written, without its "=" (an array formula's text is its `text`)."""
    text = getattr(value, "text", None) or str(value)
    return text[1:] if text.startswith("=") else text


# --- input rules (data validations) -----------------------------------------------------------------------------------

KINDS = {"whole": "a whole number", "decimal": "a number", "date": "a date", "time": "a time",
         "textLength": "text with a length"}
LIMITS = {"between": "between {a} and {b}", "notBetween": "not between {a} and {b}", "equal": "equal to {a}",
          "notEqual": "not equal to {a}", "greaterThan": "greater than {a}", "lessThan": "less than {a}",
          "greaterThanOrEqual": "at least {a}", "lessThanOrEqual": "at most {a}"}
EXCEL_EPOCH = date(1899, 12, 30)  # day 0 of the 1900 date system: a date rule's bound 46000 is 2025-12-09


@dataclass(frozen=True)
class _Look:
    """What resolving a list needs: the rule's sheet, every sheet's values, and the defined names it can see."""

    sheet: str
    grids: Mapping[str, Sequence[Sequence[str]]]
    names: Mapping[str, list[tuple[str, str]]]


def _rules(validations: Iterable[DataValidation], look: _Look, size: tuple[int, int]) -> dict[Pos, str]:
    """Each cell's input rule in words, within `size` (rows, columns). Where rules overlap, the first in the file wins."""
    out: dict[Pos, str] = {}
    for dv in validations:
        words = rule_words(dv, look)
        if words:
            for pos in _cells(dv.sqref.ranges, size):
                out.setdefault(pos, words)
    return out


def _cells(ranges: Iterable[CellRange], size: tuple[int, int]) -> Iterator[Pos]:
    for rng in ranges:
        for r in range(rng.min_row, min(rng.max_row, size[0]) + 1):
            yield from ((r, c) for c in range(rng.min_col, min(rng.max_col, size[1]) + 1))


def rule_words(dv: DataValidation, look: _Look) -> str:
    """An input rule in words: a list's choices, a number, date, time or text-length rule with its bounds, or a custom
    formula; then the buyer's note and error text, when the rule has them. "" for a rule that allows anything."""
    kind = getattr(dv, "type", None)
    if kind == "list":
        words = _choice_words(getattr(dv, "formula1", None) or "", look)
    elif kind in KINDS:
        a, b = (_bound(getattr(dv, f, None), kind) for f in ("formula1", "formula2"))
        words = f"must be {KINDS[kind]} " + LIMITS.get(getattr(dv, "operator", None) or "between", LIMITS["between"]).format(a=a, b=b)
    elif kind == "custom":
        words = f"must make the formula {_bound(getattr(dv, 'formula1', None), kind)} true"
    else:
        return ""
    return words + _messages(dv)


def _bound(formula: str | None, kind: str) -> str:
    """A rule's bound as written; a date rule's day number as an ISO date."""
    text = (formula or "").removeprefix("=")
    if kind == "date" and re.fullmatch(r"\d+(\.0+)?", text):
        return (EXCEL_EPOCH + timedelta(days=int(float(text)))).isoformat()
    return text


def _messages(dv: DataValidation) -> str:
    """`; the cell's note says "..."` and `; a wrong entry shows "..."`, for the texts the rule has."""
    note = " ".join(" ".join(str(getattr(dv, f, None) or "").split()) for f in ("promptTitle", "prompt")).strip()
    error = " ".join(" ".join(str(getattr(dv, f, None) or "").split()) for f in ("errorTitle", "error")).strip()
    return (f'; the cell\'s note says "{note}"' if note else "") + (f'; a wrong entry shows "{error}"' if error else "")


def _choice_words(formula: str, look: _Look) -> str:
    """A list rule's choices: typed into the rule (`"Yes,No"`), the values of a range (`Lists!$A$1:$A$9`, on the rule's
    own sheet when no sheet is named), or of a defined name that points at one range. Anything else (INDIRECT, OFFSET,
    any formula) is not worked out: `choices given by the formula INDIRECT($B2), not read`."""
    text = formula.strip().removeprefix("=")
    typed = text.startswith('"') and text.endswith('"') and len(text) >= 2
    items = [i.strip() for i in text[1:-1].split(",")] if typed else _list_values(text, look)
    if items is None:
        return f"choices given by the formula {text}, not read"
    if not items:
        return f"choose from the cells {text}, which are empty"
    return "choose one of: " + capped(items, MAX_CHOICES)


def _list_values(text: str, look: _Look) -> list[str] | None:
    """The values of the cells a list points at, in order, blanks left out; None when it does not point at one range
    of a sheet of this workbook."""
    target = look.names.get(text)
    if target is not None:
        if len(target) != 1:
            return None
        text = "'" + target[0][0].replace("'", "''") + "'!" + target[0][1]
    ref = parse_ref(text, look.sheet)
    grid = look.grids.get(ref.sheet) if ref is not None else None
    if ref is None or grid is None:
        return None
    lay = Layout(ref.sheet, grid, 0, ())
    bottom = ref.bottom or len(grid)
    right = ref.right or max((len(r) for r in grid), default=0)
    return [v for r in range(ref.top or 1, bottom + 1) for c in range(ref.left or 1, right + 1) if (v := lay.value(r, c))]


def capped(items: Sequence[str], limit: int) -> str:
    """Items joined with commas; past `limit`, the first `limit` and "and N more"."""
    shown = [i for i in items if i][:limit]
    more = len([i for i in items if i]) - len(shown)
    return ", ".join(shown) + (f", and {more} more" if more > 0 else "")


# --- references -------------------------------------------------------------------------------------------------------

_CELL = r"\$?[A-Z]{1,3}\$?\d+"
_A1 = re.compile(rf"{_CELL}(?::{_CELL})?|\$?[A-Z]{{1,3}}:\$?[A-Z]{{1,3}}|\$?\d+:\$?\d+")
_PART = re.compile(r"(\$?)([A-Z]{1,3})(\$?)(\d+)")
WHOLE = 0  # the top and bottom of a whole column, or the left and right of a whole row


@dataclass(frozen=True)
class Ref:
    """A cell or a range: its sheet and its bounds (1-based; WHOLE for a whole column's rows or a whole row's columns)."""

    sheet: str
    top: int
    left: int
    bottom: int
    right: int


def _split_sheet(text: str) -> tuple[str, str]:
    """`'My sheet'!A1` -> ("My sheet", "A1"); "" for no sheet."""
    if "!" not in text:
        return "", text
    sheet, _, cells = text.rpartition("!")
    if sheet.startswith("'") and sheet.endswith("'"):
        sheet = sheet[1:-1].replace("''", "'")
    return sheet, cells


def parse_ref(text: str, own_sheet: str) -> Ref | None:
    """A reference in A1 style (`$C$4`, `F8:H8`, `F:F`, `8:8`, `Sheet!A1`); None for anything else (a defined name)."""
    sheet, cells = _split_sheet(text)
    if not _A1.fullmatch(cells):
        return None
    left, top, right, bottom = range_boundaries(cells)
    return Ref(sheet or own_sheet, top or WHOLE, left or WHOLE, bottom or WHOLE, right or WHOLE)


def _tokens(formula: str) -> list[Token] | None:
    try:
        return list(Tokenizer("=" + formula).items)
    except (TokenizerError, ValueError, IndexError):
        return None


def formula_shape(formula: str, at: Pos) -> str:
    """The formula with every cell reference written relative to the cell it is in, R1C1 style (`R[0]C[-2]`, `R4C3`
    for a fixed one): a formula copied down a column or along a row keeps one shape. A formula that cannot be read into
    tokens is its own shape."""
    tokens = _tokens(formula)
    if tokens is None:
        return formula

    def relative(m: re.Match[str]) -> str:
        col = column_index_from_string(m[2])
        r = m[4] if m[3] else f"[{int(m[4]) - at[0]}]"
        return f"R{r}C" + (str(col) if m[1] else f"[{col - at[1]}]")

    out = []
    for t in tokens:
        sheet, cells = _split_sheet(t.value)
        ranged = t.type == Token.OPERAND and t.subtype == Token.RANGE and _A1.fullmatch(cells)
        out.append(t.value[: len(t.value) - len(cells)] + _PART.sub(relative, cells) if ranged else t.value)
    return "".join(out)


# --- formulas in words ------------------------------------------------------------------------------------------------


def formula_words(formula: str, at: Pos, *, sheet: Layout, book: Mapping[str, Layout]) -> str:
    """A formula in the sheet's own words. Each reference is named (`ref_words`); a function keeps its name as written
    (without Excel's `_xlfn.` prefix); `*` becomes `×`; an operator between two terms has a space on each side; an
    argument separator is ", ". A formula that cannot be read into tokens stays as written."""
    tokens = _tokens(formula)
    if tokens is None:
        return formula
    out: list[str] = []
    for t in tokens:
        if t.type == Token.OPERAND and t.subtype == Token.RANGE:
            out.append(ref_words(t.value, at, sheet=sheet, book=book))
        elif t.type == Token.OP_IN:
            out.append(" × " if t.value == "*" else f" {t.value} ")
        elif t.type == Token.SEP:
            out.append(", " if t.subtype == Token.ARG else "; ")
        elif t.type != Token.WSPACE:
            out.append(t.value.removeprefix("_xlfn.").removeprefix("_xlws."))
    return "".join(out)


def ref_words(text: str, at: Pos, *, sheet: Layout, book: Mapping[str, Layout]) -> str:
    """A reference named (a defined name, or a sheet this workbook does not hold, stays as written):
    - a single cell: `cell_words`;
    - a range: its columns by header (`Year 1 to Year 3`; left out for the formula's own column) and its rows by name
      (`rows B-1 to B-10`; left out for the formula's own row);
    - on another sheet: the words above, then ` on <sheet>`."""
    ref = parse_ref(text, sheet.title)
    target = book.get(ref.sheet) if ref is not None else None
    if ref is None or target is None:
        return text
    same = target.title == sheet.title
    here = at if same else (0, 0)
    if ref.top == ref.bottom != WHOLE and ref.left == ref.right != WHOLE:
        words = cell_words(target, (ref.top, ref.left), here)
    else:
        words = _range_words(target, ref, here)
    return words if same else f"{words} on {target.title}"


def cell_words(sheet: Layout, cell: Pos, at: Pos) -> str:
    """A single cell named, the first rule that applies:
    1. in the formula's own row: its column's header;
    2. in a data row and the formula's own column: that row's name;
    3. in a data row: `<header> of <row name>`;
    4. the label to its left (a fill-in line such as `Annual increase cap (%):` names the cell beside it);
    5. its address (`C4`)."""
    row, col = cell
    if row == at[0] and sheet.header_row:
        return sheet.column_name(col)
    if row in sheet.data_rows:
        return sheet.row_name(row) if col == at[1] else f"{sheet.column_name(col)} of {sheet.row_name(row)}"
    return sheet.label(row, col) or f"{get_column_letter(col)}{row}"


def _range_words(sheet: Layout, ref: Ref, at: Pos) -> str:
    if ref.left == WHOLE:  # whole rows
        cols = ""
    elif ref.left == ref.right:
        own = ref.left == at[1] and ref.top != WHOLE and ref.top != ref.bottom
        cols = "" if own else sheet.column_name(ref.left)
    else:
        cols = f"{sheet.column_name(ref.left)} to {sheet.column_name(ref.right)}"
    if ref.top == WHOLE:  # whole columns
        return f"all of {cols}"
    if ref.top == ref.bottom:
        rows = "" if ref.top == at[0] and cols else f"row {sheet.row_name(ref.top) or ref.top}"
    else:
        rows = _span_words(sheet, ref.top, ref.bottom)
    return ", ".join(p for p in (cols, rows) if p)


def _span_words(sheet: Layout, top: int, bottom: int) -> str:
    """Rows `top` to `bottom` by the names of the first and last data rows in them; by sheet row number when there are
    none or a name is longer than MAX_ROW_NAME."""
    inside = [r for r in sheet.data_rows if top <= r <= bottom]
    if inside:
        first, last = sheet.row_name(inside[0]), sheet.row_name(inside[-1])
        if max(len(first), len(last)) <= MAX_ROW_NAME:
            return f"rows {first} to {last}" if len(inside) > 1 else f"row {first}"
    return f"sheet rows {top} to {bottom}"


# --- statements -------------------------------------------------------------------------------------------------------


def join(words: Sequence[str]) -> str:
    """`a`, `a and b`, `a, b and c`."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _runs(sheet: Layout, rows: Iterable[int]) -> list[list[int]]:
    """Data rows in runs of rows next to each other among the data rows."""
    index = {r: i for i, r in enumerate(sheet.data_rows)}
    runs: list[list[int]] = []
    for r in sorted(rows):
        if runs and index[r] == index[runs[-1][-1]] + 1:
            runs[-1].append(r)
        else:
            runs.append([r])
    return runs


def rows_words(sheet: Layout, rows: Iterable[int]) -> str:
    """Data rows named in runs: a run is rows next to each other among the data rows (a band, a blank row or a heading
    between them does not break it). A run of one is `B-9`, of two `B-9, B-10`, longer `B-1 to B-10`. Rows are named
    by their first value when every one is at most MAX_ROW_NAME long, else by sheet row number (`sheet rows 8 to 17`).
    At most MAX_RUNS runs, then `and N more runs of rows`."""
    runs = _runs(sheet, rows)
    named = all(len(sheet.row_name(r)) <= MAX_ROW_NAME for run in runs for r in run)
    name = sheet.row_name if named else str
    items: list[str] = []
    for run in runs[:MAX_RUNS]:
        ends = [name(run[0]), name(run[-1])]
        items += ends[:1] if len(run) == 1 else ends if len(run) == 2 else [" to ".join(ends)]
    if len(runs) > MAX_RUNS:
        items.append(f"{len(runs) - MAX_RUNS} more runs of rows")
    many = sum(len(run) for run in runs) > 1
    head = ("rows" if many else "row") if named else ("sheet rows" if many else "sheet row")
    return f"{head} {join(items)}"


def _shade_words(shade: str, empty: bool) -> str:
    return ("empty cells shaded" if empty else "shaded") + (f" {shade}" if shade else "")


OPEN_WORDS = "open for input"


@dataclass(frozen=True)
class _Here:
    """The sheet being said, what code read of it, and the workbook's other sheets (for references to them)."""

    sheet: Layout
    work: SheetWorkings
    book: Mapping[str, Layout]

    def words(self, pos: Pos) -> str:
        return formula_words(self.work.formulas[pos], pos, sheet=self.sheet, book=self.book)


def _facts(here: _Here, pos: Pos, *, calculated: bool = True, shaded: bool = True) -> list[str]:
    """What is said of one cell, in this order: how it is calculated, its shading, its input rule, that it is open."""
    work, out = here.work, []
    if calculated and pos in work.formulas:
        out.append("calculated as " + here.words(pos))
    if shaded and pos in work.shading:
        out.append(_shade_words(work.shading[pos], not here.sheet.value(*pos)))
    if pos in work.rules:
        out.append(work.rules[pos])
    if work.protected and pos in work.open_cells:
        out.append(OPEN_WORDS)
    return out


def along_rows(sheet: Layout, work: SheetWorkings) -> list[tuple[int, list[int]]]:
    """Formula cells said by row, not by column: cells of one formula shape that all lie in one data row, two or more
    (a subtotal row). Each is `(row, columns)`, in sheet order."""
    by_shape: dict[str, list[Pos]] = defaultdict(list)
    data = set(sheet.data_rows)
    for pos, formula in sorted(work.formulas.items()):
        if pos[0] in data:
            by_shape[formula_shape(formula, pos)].append(pos)
    out = [(cells[0][0], [c for _, c in cells]) for cells in by_shape.values()
           if len(cells) > 1 and len({r for r, _ in cells}) == 1]
    return sorted(out)


def _row_line(here: _Here, cluster: tuple[int, list[int]]) -> str:
    """`<row name>: Year 1, Year 2 and Year 3 each calculated as SUM(rows B-1 to B-10)`; when the words differ by
    column, `Year 1 calculated as ...; Year 2 calculated as ...`."""
    row, cols = cluster
    sheet = here.sheet
    words = [here.words((row, c)) for c in cols]
    if len(set(words)) == 1:
        said = f"{join([sheet.column_name(c) for c in cols])} each calculated as {words[0]}"
    else:
        said = "; ".join(f"{sheet.column_name(c)} calculated as {w}" for c, w in zip(cols, words))
    return f"{sheet.row_name(row)}: {said}"


def _column_lines(here: _Here, skip: set[Pos]) -> list[str]:
    """One line per set of columns and data rows that share the same facts: the cells of a column are grouped by their
    facts, and columns whose groups have the same facts and the same rows are joined. Sorted by first column, then
    first row. `skip` are formula cells said by row (their other facts are still said here)."""
    sheet, work = here.sheet, here.work
    data = set(sheet.data_rows)
    cells = {p for p in (*work.formulas, *work.shading, *work.rules, *work.open_cells) if p[0] in data}
    groups: dict[tuple[int, tuple[str, ...]], list[int]] = defaultdict(list)
    for pos in sorted(cells):
        facts = tuple(_facts(here, pos, calculated=pos not in skip))
        if facts:
            groups[(pos[1], facts)].append(pos[0])
    joined: dict[tuple[tuple[str, ...], tuple[int, ...]], list[int]] = defaultdict(list)
    for (col, said), rows in groups.items():
        joined[(said, tuple(rows))].append(col)
    order = sorted(joined.items(), key=lambda kv: (kv[1][0], kv[0][1][0]))
    return [f"{join([sheet.column_name(c) for c in cols])}, {rows_words(sheet, rows)}: {'; '.join(said)}"
            for (said, rows), cols in order]


def _cell_lines(here: _Here) -> list[str]:
    """Cells outside the data rows and the header that are calculated, have an input rule or are open, each named by
    the label to its left (or its address): `Proposer type: choose one of: ...`. Their shading is shown in the row's
    own unit instead."""
    sheet, work = here.sheet, here.work
    data = set(sheet.data_rows) | {sheet.header_row}
    cells = sorted(p for p in {*work.formulas, *work.rules, *work.open_cells} if p[0] not in data)
    return [f"{sheet.label(*pos) or get_column_letter(pos[1]) + str(pos[0])}: {'; '.join(_facts(here, pos, shaded=False))}"
            for pos in cells]


def sheet_statements(sheet: Layout, work: SheetWorkings, book: Mapping[str, Layout]) -> list[str]:
    """The statements of one sheet, without the `(workbook) <sheet>: ` prefix: its protection, its cells outside the
    table, its columns, then its rows."""
    here = _Here(sheet, work, book)
    out = []
    if work.protected:
        out.append("the sheet is protected; " + ("only the cells said below to be open for input can be changed"
                                                 if work.open_cells else "none of its cells can be changed"))
    clusters = along_rows(sheet, work)
    out += _cell_lines(here)
    out += _column_lines(here, {(r, c) for r, cols in clusters for c in cols})
    out += [_row_line(here, cl) for cl in clusters]
    return out


def statements(book: Mapping[str, Layout], work: Workings) -> list[tuple[str, str]]:
    """Every statement of a workbook as `(sheet title, text)`, sheet by sheet in order; at most MAX_STATEMENTS, the
    last saying how many were left out. A workbook over CELL_LIMIT gets one statement saying it was not read."""
    if work.too_big:
        return [("", f"{WORKBOOK_TEXT} How this workbook works (formulas, input rules, shading, protection) was not "
                     f"read: it has {work.cells:,} cells, more than the limit of {CELL_LIMIT:,}.")]
    out: list[tuple[str, str]] = []
    if work.structure_locked:
        out.append(("", f"{WORKBOOK_TEXT} The workbook is protected: its sheets cannot be added, removed, renamed "
                        "or moved."))
    for title, sheet in book.items():
        lines = sheet_statements(sheet, work.sheets[title], book) if title in work.sheets else []
        out += [(title, f"{WORKBOOK_TEXT} {title}: {line}.") for line in lines]
    if len(out) > MAX_STATEMENTS:
        left = len(out) - (MAX_STATEMENTS - 1)
        out = out[: MAX_STATEMENTS - 1] + [("", f"{WORKBOOK_TEXT} {left} more statements about how this workbook "
                                                f"works were left out (limit {MAX_STATEMENTS}).")]
    return out
