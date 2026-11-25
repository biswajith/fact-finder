"""Moved to `fact_extractor.read`. This module keeps the old names for the callers that have not moved
yet (a reader returns `SourceUnit` rows; `read_document` gives the old `TaggedDocument`); the phase that
moves them deletes it."""

from __future__ import annotations

from pathlib import Path

from .models import TaggedDocument
from .read import files as _files
from .read.files import form_of
from .read.notes import cut_notes, read_json
from .tagging import to_tagged_document
from .domain.units import SourceUnit
from .read.tag import tag

__all__ = ["cut_notes", "cut_sheet", "form_of", "plain_text", "read", "read_document", "read_json", "read_word"]


def read(data: bytes, name: str) -> list[SourceUnit]:
    """The units of any file that is not a PDF."""
    if form_of(name, data) == "pdf":
        raise ValueError("pdf units come from runs.tag_pdf; use read_document")
    return _files.source_units(data, name)


def read_document(data: bytes, name: str, doc_id: str, runs_root: str | Path = "runs") -> TaggedDocument:
    """The tagged document of any file: a PDF with its layout, anything else from `read`."""
    doc = to_tagged_document(tag(_files.read_bytes(data, name, doc_id)))
    if not doc.tagged_text and form_of(name, data) == "pdf":
        doc.tagged_text = "\n"
    return doc


def plain_text(data: bytes, name: str, words: int | None = None, pages: int | None = None) -> str:
    return _files.plain_text(data, name, words=words, pages=pages)


def cut_sheet(data: bytes, name: str) -> list[SourceUnit]:
    from .read.sheet import cut_sheet as _cut

    return _cut(data, name)


def read_word(data: bytes) -> list[SourceUnit]:
    from .read.word import read_word as _read

    return _read(data)
