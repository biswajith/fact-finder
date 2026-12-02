"""Cutting pages of blocks into units (spec 4.1): headings, sentences, list items, table rows and pictures get their IDs."""

from __future__ import annotations

from ..domain.types import DocId, Kind, UnitId
from ..domain.units import PICTURE_TEXT, BBox, Document, Unit
from .blocks import Block, Heading, Page, Paragraph, Picture, Span, Table
from .split import split_long, split_sentences, table_row_text


def _union(boxes: list[BBox]) -> BBox | None:
    if not boxes:
        return None
    return (
        round(min(b[0] for b in boxes), 1),
        round(min(b[1] for b in boxes), 1),
        round(max(b[2] for b in boxes), 1),
        round(max(b[3] for b in boxes), 1),
    )


def _join_spans(spans: list[Span]) -> tuple[str, list[tuple[int, int, BBox | None]]]:
    """The text of a paragraph, and where each line of it starts and ends in that text."""
    parts: list[str] = []
    offsets: list[tuple[int, int, BBox | None]] = []
    pos = 0
    for sp in spans:
        t = sp.text.strip()
        if not t:
            continue
        if parts:
            # Re-join words hyphenated over a line break: "manage-" + "ment", "Self-" + "Insurance".
            if parts[-1].endswith("-") and t[:1].isalpha():
                if t[:1].islower():
                    parts[-1] = parts[-1][:-1]
                    pos -= 1
            else:
                parts.append(" ")
                pos += 1
        parts.append(t)
        offsets.append((pos, pos + len(t), sp.bbox))
        pos += len(t)
    return "".join(parts), offsets


class _Cutter:
    """The state of one pass over the pages: the units so far, the current section and the last table header."""

    def __init__(self, doc_id: DocId) -> None:
        self.doc_id = doc_id
        self.units: list[Unit] = []
        self.section = ""
        self.prev_header: list[str] | None = None
        self.page: Page | None = None
        self.n_sent = self.n_head = self.n_table = self.n_picture = 0

    def start_page(self, page: Page) -> None:
        self.page = page
        self.n_sent = self.n_head = self.n_table = self.n_picture = 0

    def add(self, uid: str, text: str, *, bbox: BBox | None, kind: Kind) -> None:
        page = self.page
        assert page is not None
        self.units.append(Unit(UnitId(uid), kind, text, page.number, page.label, self.section, bbox))

    def heading(self, block: Heading) -> None:
        assert self.page is not None
        self.n_head += 1
        self.section = " ".join(block.text.split())
        self.add(f"p{self.page.number}.h{self.n_head}", self.section, bbox=block.bbox, kind="heading")

    def paragraph(self, block: Paragraph) -> None:
        assert self.page is not None
        text, offsets = _join_spans(block.spans)
        kind: Kind = "list_item" if block.list_item else "sentence"
        # A list item is split like any paragraph; its first sentence is the item.
        for k, (s0, e0) in enumerate(split_sentences(text)):
            if k:
                kind = "sentence"
            for s, e in split_long(text, s0, e0):
                self.n_sent += 1
                boxes = [b for (a, z, b) in offsets if b and a < e and z > s]
                self.add(f"p{self.page.number}.{self.n_sent}", text[s:e].strip(), bbox=_union(boxes), kind=kind)

    def table(self, block: Table, first_on_page: bool) -> None:
        assert self.page is not None
        self.n_table += 1
        header = block.header
        # A table continued from the previous page without its own header.
        if not any(h.strip() for h in header) and self.prev_header and first_on_page:
            header = self.prev_header
        self.prev_header = header
        for r, row in enumerate(block.rows, start=1):
            if not any((c or "").strip() for c in row):
                continue
            bbox = block.row_bboxes[r - 1] if r - 1 < len(block.row_bboxes) else None
            self.add(f"p{self.page.number}.t{self.n_table}r{r}", table_row_text(header, row), bbox=bbox, kind="table_row")

    def picture(self, block: Picture) -> None:
        """A picture has its own counter, so it never moves the IDs of the text around it."""
        assert self.page is not None
        self.n_picture += 1
        self.add(f"p{self.page.number}.f{self.n_picture}", PICTURE_TEXT, bbox=block.bbox, kind="picture")

    def block(self, index: int, block: Block) -> None:
        if isinstance(block, Heading):
            self.heading(block)
        elif isinstance(block, Paragraph):
            self.paragraph(block)
        elif isinstance(block, Picture):
            self.picture(block)
        else:
            self.table(block, index == 0)


def cut_pages(doc_id: str, pages: list[Page], source_name: str = "") -> Document:
    """The units of a document read page by page. A sentence that runs over a page break gets the ID of the
    page where it starts; a continued table restarts its row numbers on the new page and reuses the header."""
    cutter = _Cutter(DocId(doc_id))
    for page in pages:
        cutter.start_page(page)
        index = 0  # a picture does not count: a table under a picture is still the first text on its page
        for block in page.blocks:
            cutter.block(index, block)
            index += not isinstance(block, Picture)
    return Document(DocId(doc_id), tuple(cutter.units), len(pages), source_name)
