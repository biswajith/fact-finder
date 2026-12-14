"""The questions a bid manager sends the buyer: every conflict that is open and was asked ("Ask the buyer"), one row each, as a
CSV or a Word file. Pure: the rows are built from the conflicts and their sources, the files from the rows."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Sequence
from datetime import date

from ..domain.records import Rec, sub, text

COLUMNS = ("No.", "Document", "Section", "Page", "Question")
TITLE = "Questions for the buyer"


def _joined(sources: Sequence[Rec], key: str) -> str:
    """The distinct non-empty values of `key` over the sources, first seen first, joined with "; "."""
    return "; ".join(dict.fromkeys(v for s in sources if (v := text(s, key))))


def rows(conflicts: Sequence[Rec], sources_of: Callable[[Rec], Sequence[Rec]]) -> list[dict[str, str]]:
    """One row for each open conflict that has `asked`, in the order given, numbered from 1. The question is the words sent
    with "Ask the buyer", else the conflict's title; document, section and page come from its sources."""
    out: list[dict[str, str]] = []
    for c in conflicts:
        asked = sub(c, "asked")
        if c.get("status") != "open" or not asked:
            continue
        found = sources_of(c)
        out.append({"No.": str(len(out) + 1), "Document": _joined(found, "doc_label"), "Section": _joined(found, "section"),
                    "Page": _joined(found, "page"), "Question": text(asked, "text") or text(c, "title")})
    return out


def to_csv(found: Sequence[dict[str, str]]) -> bytes:
    """UTF-8, a header row, the columns above."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS)
    w.writeheader()
    w.writerows(found)
    return buf.getvalue().encode("utf-8")


def to_docx(found: Sequence[dict[str, str]], bid_name: str, today: date | None = None) -> bytes:
    """A heading, a line with the bid's name and the date, and one table: a header row and a row for each question."""
    from docx import Document  # imported here: python-docx loads only when a file is made

    doc = Document()
    doc.add_heading(TITLE, level=1)
    doc.add_paragraph(f"{bid_name}, {(today or date.today()).isoformat()}")
    table = doc.add_table(rows=1, cols=len(COLUMNS))
    table.style = "Table Grid"
    for cell, name in zip(table.rows[0].cells, COLUMNS):
        cell.text = name
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for r in found:
        for cell, name in zip(table.add_row().cells, COLUMNS):
            cell.text = r[name]
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


__all__ = ["COLUMNS", "TITLE", "rows", "to_csv", "to_docx"]
