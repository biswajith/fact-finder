"""Plain values a PDF is read into: lines, tables and words, as built-in types. No PyMuPDF here."""

from __future__ import annotations

from dataclasses import dataclass

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class RawSpan:
    text: str
    size: float
    bold: bool


@dataclass(frozen=True)
class Piece:
    """One text line of a block, with its spans, as PyMuPDF reports it."""

    bbox: Box
    spans: tuple[RawSpan, ...]


@dataclass(frozen=True)
class Word:
    box: Box
    text: str
    block: int
    line: int
    index: int


@dataclass(frozen=True)
class Row:
    bbox: Box
    cells: tuple[Box | None, ...]


@dataclass(frozen=True)
class RawTable:
    bbox: Box
    rows: tuple[Row, ...]
    words: tuple[Word, ...]  # the words inside the table's box
    external_header: bool  # the header is text above the table
    extracted: tuple[tuple[str, ...], ...]  # the table finder's own text, the fallback when no word fits a cell


@dataclass(frozen=True)
class RawImage:
    """One placement of a raster image on a page."""

    bbox: Box
    digest: str  # the same image placed again (a logo on every page) has the same digest


@dataclass(frozen=True)
class RawPage:
    label: str  # the page's own label, "" when it has none
    height: float
    pieces: tuple[Piece, ...]  # text lines outside tables
    tables: tuple[RawTable, ...]
    images: tuple[RawImage, ...] = ()
