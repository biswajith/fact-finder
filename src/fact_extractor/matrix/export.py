"""The matrix as an Excel workbook for the buyer: what the proposal answers and where. No owners, no internal
citations, no rows outside the proposal (decided 2026-12-01: the matrix is buyer-facing)."""

from __future__ import annotations

import io
from collections.abc import Mapping

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .model import Part, Row
from .service import View, target_label

COLUMNS = ("Ref", "RFP reference", "Requirement", "Priority", "Proposal section", "Compliance", "Comment")
WIDTHS = (10, 34, 70, 12, 34, 12, 40)
ANSWERS = {"comply": "Comply", "partial": "Partial", "exception": "Exception", "roadmap": "Roadmap"}


def _reference(r: Row, block_labels: Mapping[str, str], doc_labels: Mapping[int, str]) -> str:
    page = f", p. {r.page}" if r.page else ""
    return f"{doc_labels.get(r.doc_no, '')}, {block_labels.get(r.block, r.ref)}{page}".strip(", ")


def requirement_text(r: Row) -> str:
    """The buyer's words where one unit holds one requirement; else the row's own text."""
    source = r.extra.get("source", "")
    return source if r.origin == "fact" and source and len(source) <= 400 else r.text


def workbook(v: View, doc_labels: Mapping[int, str], title: str) -> bytes:
    parts: dict[str, Part] = {p.key: p for p in v.parts}
    blocks = {b.block.key: b.block.label for b in v.blocks}
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Compliance matrix"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(list(COLUMNS))
    for cell in ws[3]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDE3EA")
    for n, r in enumerate(v.rows, 1):
        ref = r.ref if r.origin == "form row" else str(n)
        ws.append([ref, _reference(r, blocks, doc_labels), requirement_text(r), r.priority.capitalize(),
                   "; ".join(target_label(t, parts) for t in r.place.targets), ANSWERS.get(r.answer, ""), r.comment])
    for i, w in enumerate(WIDTHS):
        ws.column_dimensions[chr(ord("A") + i)].width = w
    for row in ws.iter_rows(min_row=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A4"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
