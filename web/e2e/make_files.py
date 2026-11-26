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
