"""Write the small files the Playwright tests upload (run once; the files are committed).

    uv run python web/e2e/make_files.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "tests")]

from apikit_bids import CALL, NOTES, RFP  # noqa: E402

HERE = Path(__file__).resolve().parent / "files"
HERE.mkdir(exist_ok=True)
(HERE / "RFP 2026-04.pdf").write_bytes(RFP)
(HERE / "Deal notes.md").write_bytes(NOTES)
(HERE / "Kickoff call.json").write_bytes(CALL)


def scope_of_work() -> bytes:
    """A Word file with a picture (read by the scripted picture model) and a table whose rows state requirements."""
    import io

    import docx
    import pymupdf
    from docx.shared import Cm

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 400, 200), False)
    pix.set_rect(pix.irect, (40, 110, 170))
    d = docx.Document()
    d.add_heading("Scope of work", 1)
    d.add_paragraph("The service is shown below.")
    d.add_picture(io.BytesIO(bytes(pix.tobytes("png"))), width=Cm(10))
    d.add_paragraph("Table 1: Attendance times.")
    t = d.add_table(rows=3, cols=2)
    for c, v in zip([c for r in t.rows for c in r.cells], ["Priority", "Attendance", "P1", "must attend within 2 hours", "P2", "must attend within 24 hours"]):
        c.text = v
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


(HERE / "Scope of work.docx").write_bytes(scope_of_work())
