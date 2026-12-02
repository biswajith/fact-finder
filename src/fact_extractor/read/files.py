"""Reading a file: one format dispatch, and the document it gives. A file is read by its format alone, never
by its document type (DECISIONS 1.6): what a document is and who speaks in it are for the model to say."""

from __future__ import annotations

from pathlib import Path

from ..domain.units import Document, SourceUnit
from .cut import cut_pages
from .notes import cut_notes, read_json
from .pdf import read_pdf
from .source import number_units

MAX_UNITS = 20_000  # a document with more units than this is refused before it is sent anywhere


class DocumentTooLarge(ValueError):
    """A file that cuts into more units than MAX_UNITS."""


def form_of(name: str, data: bytes) -> str:
    """The file's format (pdf, word, sheet, json or text), from its extension and its first bytes."""
    ext = Path(name).suffix.lower()
    if ext == ".pdf" or data[:5] == b"%PDF-":
        return "pdf"
    if ext == ".docx":
        return "word"
    if ext in (".csv", ".xlsx"):
        return "sheet"
    return "json" if ext == ".json" else "text"


def source_units(data: bytes, name: str) -> list[SourceUnit]:
    """The units of any file that is not a PDF."""
    form = form_of(name, data)
    if form == "word":
        from .word import read_word  # imported here: python-docx and openpyxl load only when such a file is read

        return read_word(data)
    if form == "sheet":
        from .sheet import cut_sheet

        return cut_sheet(data, name)
    if form == "json":
        return read_json(data)
    if form == "text":
        return cut_notes(data.decode("utf-8-sig", errors="replace"))
    raise ValueError("a PDF has pages, not source units; use read_bytes")


def read_bytes(data: bytes, name: str, doc_id: str | None = None) -> Document:
    """The document of a file's bytes. `name` gives the format; `doc_id` defaults to the name without its suffix."""
    doc_id = Path(name).stem if doc_id is None else doc_id
    form = form_of(name, data)
    if form == "pdf":
        doc = cut_pages(doc_id, read_pdf(data), name)
    elif form == "word":
        from .word import read_word_pictures

        units, refs = read_word_pictures(data)
        doc = number_units(doc_id, units, name, refs=refs)[0]
    else:
        doc = number_units(doc_id, source_units(data, name), name)[0]
    if len(doc.units) > MAX_UNITS:
        raise DocumentTooLarge(f"{name} has {len(doc.units)} units; the limit is {MAX_UNITS}")
    return doc


def read(path: str | Path, doc_id: str | None = None) -> Document:
    """The document in the file at `path`."""
    p = Path(path)
    return read_bytes(p.read_bytes(), p.name, doc_id)


def plain_text(data: bytes, name: str, *, words: int | None = None, pages: int | None = None) -> str:
    """The text of any file, one unit (or PDF line) a line, up to `words` words and, for a PDF, its
    first `pages` pages: what the model reads to say what a document is. Empty for a file that
    cannot be read."""
    try:
        if form_of(name, data) == "pdf":
            from . import mupdf

            lines = mupdf.plain_pdf_text(data, pages)
        else:
            lines = [u.text for u in source_units(data, name) if u.kind != "picture"]
    except Exception:  # an unreadable file is still a document the user can classify by hand
        return ""
    return _first_words(lines, words)


def _first_words(lines: list[str], words: int | None) -> str:
    out: list[str] = []
    left = words
    for line in lines:
        parts = line.split()
        if not parts:
            continue
        if left is None:
            out.append(" ".join(parts))
            continue
        out.append(" ".join(parts[:left]))
        left -= len(parts)
        if left <= 0:
            break
    return "\n".join(out)
