"""The one place PyMuPDF is used: it turns a PDF into plain typed values (lines, tables, words).

PyMuPDF ships no usable types, so this module is the boundary: every value is converted to a built-in
type here, and the layout logic in `pdf.py` is fully typed. mypy's untyped-call check is switched off
for this module only (pyproject.toml).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pymupdf

from .raw import Box, Piece, RawImage, RawPage, RawSpan, RawTable, Row, Word

def _box(values: tuple[float, ...] | list[float]) -> Box:
    return (float(values[0]), float(values[1]), float(values[2]), float(values[3]))


def _spans(raw_spans: list[dict[str, object]]) -> tuple[RawSpan, ...]:
    out = []
    for s in raw_spans:
        text = str(s["text"])
        if text.strip():
            flags = int(str(s["flags"]))
            out.append(RawSpan(text, float(str(s["size"])), bool(flags & 16 or "Bold" in str(s["font"]))))
    return tuple(out)


def _pieces(page: pymupdf.Page, table_rects: list[pymupdf.Rect]) -> tuple[Piece, ...]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0 or any(pymupdf.Rect(b["bbox"]).intersects(r) for r in table_rects):
            continue
        for line in b["lines"]:
            spans = _spans(line["spans"])
            if spans:
                out.append(Piece(_box(line["bbox"]), spans))
    return tuple(out)


def _table(page: pymupdf.Page, table: pymupdf.table.Table) -> RawTable:
    words = tuple(
        Word(_box(w[:4]), str(w[4]), int(w[5]), int(w[6]), int(w[7]))
        for w in page.get_text("words", clip=pymupdf.Rect(table.bbox))
    )
    rows = tuple(
        Row(_box(r.bbox), tuple(_box(c) if c else None for c in r.cells)) for r in table.rows
    )
    header = table.header
    extracted = tuple(tuple(str(c or "") for c in r) for r in (table.extract() or []))
    return RawTable(_box(table.bbox), rows, words, bool(header and header.external), extracted)


def _found_tables(page: pymupdf.Page) -> list[pymupdf.table.Table]:
    try:
        return list(page.find_tables().tables)
    except Exception:  # table finder is best effort
        return []


def _images(page: pymupdf.Page) -> tuple[RawImage, ...]:
    """Every placement of a raster image on the page. Vector drawings are not images and are not read."""
    try:
        infos = page.get_image_info(hashes=True)
    except Exception:  # an image the library cannot describe is left out
        return ()
    out = []
    for info in infos:
        digest = info.get("digest")
        out.append(RawImage(_box(info["bbox"]), digest.hex() if isinstance(digest, bytes) else str(info.get("number", ""))))
    return tuple(out)


def _page(page: pymupdf.Page) -> RawPage:
    tables = _found_tables(page)
    pieces = _pieces(page, [pymupdf.Rect(t.bbox) for t in tables])
    return RawPage(str(page.get_label() or ""), float(page.rect.height), pieces, tuple(_table(page, t) for t in tables),
                   _images(page))


def load_pdf(source: Path | str | bytes) -> list[RawPage]:
    """The pages of a PDF file (a path) or of its bytes."""
    doc = pymupdf.open(stream=source, filetype="pdf") if isinstance(source, bytes) else pymupdf.open(str(source))
    with doc:
        return [_page(doc[i]) for i in range(doc.page_count)]


def plain_pdf_text(data: bytes, pages: int | None) -> list[str]:
    """The text lines of the first `pages` pages (all when None) of a PDF's bytes."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        count = doc.page_count if pages is None else min(pages, doc.page_count)
        return "\n".join(str(doc[i].get_text()) for i in range(count)).splitlines()


def page_count(data: bytes) -> int:
    """The number of pages of a PDF; 0 when it cannot be opened."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            return int(doc.page_count)
    except Exception:  # an unreadable file is still a document the user can classify by hand
        return 0


def render_page(pdf: Path, page: int, boxes: Sequence[Box | None], *, zoom: float = 1.5) -> bytes:
    """PNG of the 1-based `page` of the PDF file at `pdf`, each box ([x0, y0, x1, y1], PDF points, top-left origin) drawn as a
    translucent highlight (a box that is None is skipped). The file on disk is never written. A page that does not exist
    raises IndexError."""
    with pymupdf.open(str(pdf)) as doc:
        if not 1 <= page <= doc.page_count:
            raise IndexError(f"no page {page}")
        p = doc[page - 1]
        for b in boxes:
            if b is None:
                continue
            r = pymupdf.Rect(*b)
            r = pymupdf.Rect(r.x0 - 1.5, r.y0 - 1.5, r.x1 + 1.5, r.y1 + 1.5)
            p.draw_rect(r, color=(0.85, 0.45, 0.0), fill=(1.0, 0.85, 0.0), fill_opacity=0.35, width=0.8)
        return bytes(p.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png"))


def render_box(data: bytes, page: int, box: Box, *, zoom: float = 2.0) -> bytes:
    """PNG of one box ([x0, y0, x1, y1], PDF points) of the 1-based `page` of a PDF's bytes: a picture as it is printed.
    A page that does not exist raises IndexError."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if not 1 <= page <= doc.page_count:
            raise IndexError(f"no page {page}")
        pix = doc[page - 1].get_pixmap(clip=pymupdf.Rect(box), matrix=pymupdf.Matrix(zoom, zoom))
        return bytes(pix.tobytes("png"))


def to_png(data: bytes) -> bytes | None:
    """An image in a format a model does not take (BMP, TIFF) as PNG; None when it cannot be decoded (EMF, WMF)."""
    try:
        return bytes(pymupdf.Pixmap(data).tobytes("png"))
    except Exception:  # a format the library cannot open is left unread
        return None
