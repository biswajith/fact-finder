"""Reading files into documents of units, and tagging them for the model."""

from __future__ import annotations

from .blocks import Heading, Page, Paragraph, Span, Table
from .cut import cut_pages
from .check import check_upload
from .files import MAX_UNITS, DocumentTooLarge, form_of, plain_text, read, read_bytes, source_units
from .source import MAX_UNITS_PER_PAGE, number_units
from .split import escape, table_row_text
from .tag import tag, with_roles

__all__ = [
    "check_upload", "DocumentTooLarge", "Heading", "MAX_UNITS", "MAX_UNITS_PER_PAGE", "Page", "Paragraph", "Span", "Table",
    "cut_pages", "escape", "form_of", "number_units", "plain_text", "read", "read_bytes", "source_units",
    "table_row_text", "tag", "with_roles",
]
