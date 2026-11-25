"""Moved to `fact_extractor.read` (blocks, split, cut, tag). This module keeps the old names, and the old
`TaggedDocument` result, for the callers that have not moved yet; the phase that moves them deletes it."""

from __future__ import annotations

from .domain.units import BBox, Tagged, Unit
from .models import Anchor, TaggedDocument
from .read.blocks import Block, Heading, Page, Paragraph, Span, Table
from .read.cut import cut_pages
from .read.split import LONG_SENTENCE_WORDS, split_long, split_sentences, table_row_text
from .read.split import escape as _escape
from .read.tag import tag

__all__ = [
    "BBox", "Block", "Heading", "LONG_SENTENCE_WORDS", "Page", "Paragraph", "Span", "Table", "_escape",
    "split_long", "split_sentences", "table_row_text", "tag_pages", "to_tagged", "to_tagged_document",
]


def to_tagged_document(tagged: Tagged) -> TaggedDocument:
    """The old `TaggedDocument` (with `Anchor`s) of a tagged document."""
    anchors = {
        u.id: Anchor(tagged.doc_id, u.id, u.page, u.page_label, u.section, u.text, u.bbox, u.kind, u.speaker, u.side)
        for u in tagged.anchors.values()
    }
    return TaggedDocument(tagged.doc_id, anchors, tagged.text, tagged.pages)


def to_tagged(doc: TaggedDocument) -> Tagged:
    """The new `Tagged` of an old `TaggedDocument`: what `extract/` reads."""
    anchors = {a.id: Unit(a.id, a.kind, a.text, a.page, a.page_label, a.section, a.bbox, a.speaker, a.side)  # type: ignore[arg-type]
               for a in doc.anchors.values()}
    return Tagged(doc.doc_id, doc.tagged_text, anchors, doc.page_count)  # type: ignore[arg-type]


def tag_pages(doc_id: str, pages: list[Page]) -> TaggedDocument:
    doc = to_tagged_document(tag(cut_pages(doc_id, pages)))
    if not doc.tagged_text:
        doc.tagged_text = "\n"  # a document with no units has always been tagged as one empty line
    return doc
