"""Word (.docx): body paragraphs, their pictures and tables in order."""

from __future__ import annotations

import io
import re

from docx import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.table import Table
from docx.text.paragraph import Paragraph

from ..domain.types import Kind
from ..domain.units import SourceUnit, picture_text
from .split import split_sentences, table_row_text


_FILE_NAME = re.compile(r"[\w .-]+\.(?:png|jpe?g|gif|bmp|emf|wmf|tiff?|svg|webp)", re.I)
EMU_PER_PIXEL = 9525  # Word sizes a drawing in EMU; 9525 to a pixel at 96 dpi
MIN_PICTURE_PIXELS = 48  # a picture shown smaller than this on either side is a bullet, an icon or a spacer


def _shown_pixels(drawing: BaseOxmlElement) -> tuple[float, float]:
    """The size a drawing is shown at, in pixels. When Word does not say, it counts as large enough: a picture of
    unknown size is kept, not taken for an icon."""
    extent = next(drawing.iter(qn("wp:extent")), None)
    if extent is None:
        return float("inf"), float("inf")
    return int(extent.get("cx", 0)) / EMU_PER_PIXEL, int(extent.get("cy", 0)) / EMU_PER_PIXEL


def _alt_text(drawing: BaseOxmlElement) -> str:
    """The picture's alt text; a bare file name, which some tools write there, is not alt text."""
    props = next(drawing.iter(qn("wp:docPr")), None)
    alt = "" if props is None else str(props.get("descr") or props.get("title") or "").strip()
    return "" if _FILE_NAME.fullmatch(alt) else alt


def pictures_of(para: Paragraph) -> list[tuple[str, str]]:
    """The pictures in a paragraph, in order: (alt text, the picture's part in the file). A picture shown smaller
    than MIN_PICTURE_PIXELS on either side, or linked from outside the file, is left out."""
    out: list[tuple[str, str]] = []
    for drawing in para._p.iter(qn("w:drawing")):
        if min(_shown_pixels(drawing)) < MIN_PICTURE_PIXELS:
            continue
        for blip in drawing.iter(qn("a:blip")):
            part = para.part.related_parts.get(blip.get(qn("r:embed")) or "")
            if part is not None:
                out.append((_alt_text(drawing), str(part.partname).lstrip("/")))
    return out


class _Reader:
    """The units so far, the place in the file of each picture, and the page, label and section the next one belongs to."""

    def __init__(self) -> None:
        self.out: list[SourceUnit] = []
        self.refs: dict[str, str] = {}
        self.page = 1
        self.label = "1"
        self.section = ""

    def add(self, text: str, kind: Kind) -> None:
        text = " ".join(text.split())
        if text:
            self.out.append(SourceUnit(f"w{len(self.out) + 1}", text, kind, self.page, self.label, self.section))

    def heading(self, text: str, style: str) -> None:
        level = re.search(r"\d+", style)
        first_level = style == "title" or bool(level and level.group(0) == "1")
        if self.out and first_level:
            self.page += 1
        if first_level:
            self.label = text[:40]
        self.section = text
        self.add(text, "heading")

    def picture(self, alt: str, ref: str) -> None:
        key = f"w{len(self.out) + 1}"
        self.out.append(SourceUnit(key, picture_text(alt), "picture", self.page, self.label, self.section))
        self.refs[key] = ref

    def paragraph(self, para: Paragraph) -> None:
        self.paragraph_text(para)
        for alt, ref in pictures_of(para):
            self.picture(alt, ref)

    def paragraph_text(self, para: Paragraph) -> None:
        text = para.text.strip()
        if not text:
            return
        style = (para.style.name if para.style is not None and para.style.name else "").lower()
        if style.startswith("heading") or style == "title":
            self.heading(text, style)
        elif "list" in style or (para._p.pPr is not None and para._p.pPr.numPr is not None):
            self.add(text, "list_item")
        else:
            for a, b in split_sentences(text) or [(0, len(text))]:
                self.add(text[a:b], "sentence")

    def table(self, table: Table) -> None:
        rows = [[" ".join(c.text.split()) for c in r.cells] for r in table.rows]
        rows = [r for r in rows if any(r)]
        if not rows:
            return
        header = rows[0]
        if len(rows) == 1:
            self.add(" | ".join(c for c in header if c), "table_row")
        for r in rows[1:]:
            filled = [c for c in r if c]
            if len(set(filled)) == 1:
                self.add(filled[0], "sentence")
            else:
                self.add(table_row_text(header, r), "table_row")


def read_word_pictures(data: bytes) -> tuple[list[SourceUnit], dict[str, str]]:
    """A .docx: a paragraph whose style is a heading (or the title) is a heading and sets the section; a list
    paragraph is a list item; other paragraphs are split into sentences, and each picture in them is a picture
    unit after its text. A table's first row is its header, each later row a table row. A heading of the first
    level starts a new page, labelled with its text. Also: each picture unit's key → its part in the file."""
    reader = _Reader()
    for block in WordDocument(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Paragraph):
            reader.paragraph(block)
        else:
            reader.table(block)
    return reader.out, reader.refs


def read_word(data: bytes) -> list[SourceUnit]:
    """The units of a .docx (read_word_pictures, without the pictures' places in the file)."""
    return read_word_pictures(data)[0]
