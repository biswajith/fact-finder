"""The blocks a reader finds on a page, before they are cut into units: headings, paragraphs, tables and pictures."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.units import BBox


@dataclass(frozen=True)
class Span:
    """A piece of text with its position. Paragraphs are lists of spans (lines)."""

    text: str
    bbox: BBox | None = None


@dataclass(frozen=True)
class Heading:
    text: str
    bbox: BBox | None = None


@dataclass(frozen=True)
class Paragraph:
    spans: list[Span]
    list_item: bool = False

    @classmethod
    def of(cls, text: str, bbox: BBox | None = None, list_item: bool = False) -> Paragraph:
        return cls([Span(text, bbox)], list_item)


@dataclass(frozen=True)
class Table:
    header: list[str]
    rows: list[list[str]]
    row_bboxes: list[BBox | None] = field(default_factory=list)


@dataclass(frozen=True)
class Picture:
    """A picture on the page; its page and box are where it is."""

    bbox: BBox


Block = Heading | Paragraph | Table | Picture


@dataclass(frozen=True)
class Page:
    number: int  # printed page number of the PDF file, 1-based
    label: str  # footer label
    blocks: list[Block]
