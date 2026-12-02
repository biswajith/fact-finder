"""Read a text PDF into blocks: headings by font size or bold short lines, tables from the words on the page.

Page labels and running headers/footers are removed from the body text. Scanned pages (no text layer)
are out of scope (spec section 14). A raster image that is content is a picture block; a small one, one as
tall as the page, and one repeated on many pages (a logo) are not. Vector drawings are not read.
PyMuPDF is used only in `mupdf.py`; everything here works on the plain values it returns.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..domain.units import BBox
from .raw import Box, Piece, RawPage, RawTable, Word
from .blocks import Block, Heading, Page, Paragraph, Picture, Span, Table

_LABEL = re.compile(r"^[-–\s]*(?:page\s+)?([ivxlcdm]+|\d+|[A-Z]-\d+)(?:\s+of\s+\d+)?[-–\s]*$", re.I)
_BULLET = re.compile(r"^(?:[•●▪]\s*|[–\-*]\s+|\(?[a-z0-9]{1,3}[.)]\s+)", re.I)
_NUMBERED_HEADING = re.compile(r"^(?:section\s+|article\s+|part\s+)?\d+(?:\.\d+)*\.?\s+\S", re.I)
EDGE = 0.2  # top/bottom share of the page where running headers and footers live
REPEAT_SHARE = 0.4  # a line on this share of pages (at least 3) is a running header
MIN_PICTURE_POINTS = 36.0  # half an inch: a smaller image is a bullet, an icon or a rule
PAGE_SIZED = 0.9  # an image this share of the page's height or more is a scan or a background, not a picture


@dataclass(frozen=True)
class Line:
    text: str
    bbox: BBox
    size: float
    bold: bool


def read_pdf(source: Path | str | bytes) -> list[Page]:
    """The pages of a PDF, given as a path or as its bytes."""
    from . import mupdf as loader  # imported here so that importing the package does not load PyMuPDF

    raw = loader.load_pdf(source)
    lines = [group_lines(p.pieces) for p in raw]
    running = running_lines(raw, lines)
    logos = running_images(raw)
    return [_read_page(p, i + 1, lines=ls, running=running, logos=logos) for i, (p, ls) in enumerate(zip(raw, lines))]


# --- running headers and footers ------------------------------------------------------------


def _key(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(text.lower().split()))


def _at_edge(ln: Line, height: float) -> bool:
    return ln.bbox[3] < height * EDGE or ln.bbox[1] > height * (1 - EDGE)


def running_lines(raw: list[RawPage], lines: list[list[Line]]) -> set[str]:
    """The same line (digits ignored) near the edge of many pages."""
    seen: Counter[str] = Counter()
    for page, ls in zip(raw, lines):
        seen.update({_key(ln.text) for ln in ls if _at_edge(ln, page.height)})
    min_pages = max(3, int(len(raw) * REPEAT_SHARE))
    return {k for k, n in seen.items() if n >= min_pages}


# --- lines ----------------------------------------------------------------------------------


def _body_size(lines: list[Line]) -> float:
    """The size most characters on the page are set in. Per page: RFPs mix body sizes."""
    weight: Counter[float] = Counter()
    for ln in lines:
        weight[ln.size] += len(ln.text)
    return weight.most_common(1)[0][0] if weight else 10.0


def _line_of(group: list[Piece]) -> Line:
    spans = [s for p in group for s in p.spans]
    text = "  ".join("".join(s.text for s in p.spans).strip() for p in group)
    box: BBox = (
        round(min(p.bbox[0] for p in group), 1), round(min(p.bbox[1] for p in group), 1),
        round(max(p.bbox[2] for p in group), 1), round(max(p.bbox[3] for p in group), 1),
    )
    return Line(" ".join(text.split()), box, round(max(s.size for s in spans), 1), all(s.bold for s in spans))


def group_lines(pieces: tuple[Piece, ...]) -> list[Line]:
    """Text lines outside tables, with pieces on the same baseline joined ("1.0" + "PURPOSE")."""
    ordered = sorted(pieces, key=lambda p: (round(p.bbox[1]), p.bbox[0]))
    out: list[Line] = []
    group: list[Piece] = []
    for p in ordered:
        if group and abs(p.bbox[1] - group[-1].bbox[1]) < 2 and p.bbox[0] >= group[-1].bbox[2] - 1:
            group.append(p)
            continue
        if group:
            out.append(_line_of(group))
        group = [p]
    if group:
        out.append(_line_of(group))
    return out


# --- text blocks ----------------------------------------------------------------------------


def _is_heading(ln: Line, body_size: float) -> bool:
    words = len(ln.text.split())
    letters = [c for c in ln.text if c.isalpha()]
    upper = len(letters) >= 3 and all(c.isupper() for c in letters)
    short = words <= 14 and not ln.text.endswith((".", ",", ";"))
    return short and (ln.size >= body_size * 1.15 or (ln.bold and (bool(_NUMBERED_HEADING.match(ln.text)) or upper)))


class _Flow:
    """The paragraphs and headings of one page, in the order the lines come."""

    def __init__(self) -> None:
        self.items: list[tuple[float, Block]] = []
        self.para: list[Span] = []
        self.para_is_item = False
        self.para_y = 0.0
        self.prev_line: BBox | None = None

    def flush(self) -> None:
        if self.para:
            self.items.append((self.para_y, Paragraph(self.para, self.para_is_item)))
        self.para, self.para_is_item = [], False

    def feed(self, ln: Line, body_size: float) -> None:
        if _BULLET.match(ln.text):
            self.flush()
            self.para_is_item = True
            self.para_y = ln.bbox[1]
            self.para.append(Span(ln.text, ln.bbox))
            self.prev_line = ln.bbox
        elif _is_heading(ln, body_size):
            self.flush()
            self.items.append((ln.bbox[1], Heading(ln.text, ln.bbox)))
            self.prev_line = None
        else:
            self._text(ln)

    def _text(self, ln: Line) -> None:
        # A new paragraph starts after a vertical gap larger than about half a line;
        # PDF text blocks alone are not reliable paragraph boundaries.
        if self.para and self.prev_line is not None:
            line_h = self.prev_line[3] - self.prev_line[1]
            if ln.bbox[1] - self.prev_line[3] > line_h * 0.6:
                self.flush()
        if not self.para:
            self.para_y = ln.bbox[1]
        self.para.append(Span(ln.text, ln.bbox))
        self.prev_line = ln.bbox


def _text_items(raw: RawPage, lines: list[Line], running: set[str]) -> tuple[list[tuple[float, Block]], str]:
    """The paragraphs and headings of a page, and its label (printed on the page when the PDF has none)."""
    body_size = _body_size(lines)
    label = raw.label
    flow = _Flow()
    for ln in lines:
        if _at_edge(ln, raw.height):
            m = _LABEL.match(ln.text)
            if m:
                if not raw.label:
                    label = m.group(1)
                continue  # page numbers are not content
            if _key(ln.text) in running:
                continue  # running headers and footers are not content
        flow.feed(ln, body_size)
    flow.flush()
    return flow.items, label


# --- pictures -------------------------------------------------------------------------------


def running_images(raw: list[RawPage]) -> set[str]:
    """The digests of images placed on REPEAT_SHARE of the pages (and at least 3): logos and running decoration."""
    seen = Counter(d for p in raw for d in {im.digest for im in p.images})
    floor = max(3, REPEAT_SHARE * len(raw))
    return {d for d, n in seen.items() if n >= floor}


def _pictures(raw: RawPage, logos: set[str]) -> list[tuple[float, Block]]:
    """The images of a page that are content, as picture blocks at their top edge; the same image in the same
    place twice is one picture."""
    out: dict[Box, tuple[float, Block]] = {}
    for im in raw.images:
        x0, y0, x1, y1 = im.bbox
        small = min(x1 - x0, y1 - y0) < MIN_PICTURE_POINTS
        page_sized = raw.height > 0 and (y1 - y0) >= PAGE_SIZED * raw.height
        if small or page_sized or im.digest in logos:
            continue
        box = (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))
        out.setdefault(box, (y0, Picture(box)))
    return list(out.values())


# --- tables ---------------------------------------------------------------------------------


def _gap(lo: float, hi: float, v: float) -> float:
    return 0.0 if lo <= v < hi else min(abs(v - lo), abs(v - hi))


def _place_words(t: RawTable, columns: list[tuple[float, float] | None]) -> dict[tuple[int, int], list[Word]]:
    """Every word inside the table goes to the nearest row, then to that row's nearest cell: a word whose
    centre sits just outside its cell's box is not lost. A later row may be cut differently from the
    first (merged or shifted cells), so each of its cells goes to the column it overlaps most."""

    def column_of(box: Box) -> int:
        overlap = [min(box[2], c[1]) - max(box[0], c[0]) if c else -1.0 for c in columns]
        return max(range(len(columns)), key=lambda i: overlap[i])

    placed: dict[tuple[int, int], list[Word]] = {}
    for w in t.words:
        cx, cy = (w.box[0] + w.box[2]) / 2, (w.box[1] + w.box[3]) / 2
        r = min(range(len(t.rows)), key=lambda i: _gap(t.rows[i].bbox[1], t.rows[i].bbox[3], cy))
        boxes = [c for c in t.rows[r].cells if c is not None]
        if not boxes:
            continue
        box = min(boxes, key=lambda c: _gap(c[0], c[2], cx))
        placed.setdefault((r, column_of(box)), []).append(w)
    return placed


def _cells(t: RawTable) -> list[list[str]]:
    """The text of every cell, row by row, built from the words on the page.

    The table finder's own text joins a cell's characters with no regard for the gaps between words,
    so many PDFs come out as "TheproponentmustbeanOracleapproved". The words split on those gaps. A word
    belongs to the cell that holds its centre. Falls back to the finder's text when no cell holds a word.
    """
    if not t.rows:
        return []
    columns = [c if c is None else (c[0], c[2]) for c in t.rows[0].cells]  # the first row's cells are the columns
    placed = _place_words(t, columns)
    out: list[list[str]] = []
    for r in range(len(t.rows)):
        row = []
        for k in range(len(columns)):
            inside = sorted(placed.get((r, k), []), key=lambda w: (w.block, w.line, w.index))
            row.append(" ".join(w.text for w in inside))
        out.append(row)
    if not any(c for r in out for c in r):
        return [list(r) for r in t.extracted]
    return out


def _table_block(t: RawTable) -> tuple[float, Table] | None:
    data = _cells(t)
    if not data:
        return None
    # The first row names the columns. With an external header (text above the table, which the table
    # finder often takes from the paragraph before) the first row is also kept as data.
    header = data[0]
    rows = data if t.external_header else data[1:]
    boxes: list[BBox | None] = [(round(r.bbox[0], 1), round(r.bbox[1], 1), round(r.bbox[2], 1), round(r.bbox[3], 1)) for r in t.rows]
    if not t.external_header:
        boxes = boxes[1:]
    # Spacer columns: a few points wide and empty in every row. They only add "Column 3: " noise to each row's text.
    keep = [i for i in range(len(header)) if header[i].strip() or any(i < len(r) and r[i].strip() for r in rows)]
    header = [header[i] for i in keep]
    rows = [[r[i] if i < len(r) else "" for i in keep] for r in rows]
    if not header or not rows:
        return None
    return t.bbox[1], Table(header, rows, boxes)


def _read_page(raw: RawPage, number: int, *, lines: list[Line], running: set[str], logos: set[str] | None = None) -> Page:
    items, label = _text_items(raw, lines, running)
    items.extend(_pictures(raw, logos or set()))
    for t in raw.tables:
        block = _table_block(t)
        if block is not None:
            items.append(block)
    items.sort(key=lambda it: it[0])
    return Page(number, str(label or number), [blk for _, blk in items])
