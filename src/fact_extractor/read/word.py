"""Word (.docx): body paragraphs and tables in order."""

from __future__ import annotations

import io
import re

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from ..domain.types import Kind
from ..domain.units import SourceUnit
from .split import split_sentences, table_row_text


class _Reader:
    """The units so far, and the page, label and section the next one belongs to."""

    def __init__(self) -> None:
        self.out: list[SourceUnit] = []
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

    def paragraph(self, para: Paragraph) -> None:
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


def read_word(data: bytes) -> list[SourceUnit]:
    """A .docx: a paragraph whose style is a heading (or the title) is a heading and sets the section; a list
    paragraph is a list item; other paragraphs are split into sentences. A table's first row is its header,
    each later row a table row. A heading of the first level starts a new page, labelled with its text."""
    reader = _Reader()
    for block in WordDocument(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Paragraph):
            reader.paragraph(block)
        else:
            reader.table(block)
    return reader.out
