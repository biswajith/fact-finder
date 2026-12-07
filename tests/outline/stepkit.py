"""Shared by the tests of outline steps 1 to 5: the committed Durham bid read offline, and a small made-up bid built by hand."""

from __future__ import annotations

import sys
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.matrix import MatrixService, View
from fact_extractor.outline.gather import Entry, Gathered
from fact_extractor.outline.model import Item
from fact_extractor.store import Layout

_TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_TESTS / "fixtures" / "golden"))

import load  # noqa: E402  (tests/fixtures/golden/load.py)


class NoModel:
    """The matrix service never asks this: the view of a bid is built in code."""


def durham(tmp_path: Path) -> tuple[Bid, Ledger, View]:
    """The committed Durham bid, its ledger and the matrix view (no model is called)."""
    bid = Bid(Layout(load.new_runs_copy(tmp_path)), "durham")
    ledger = Ledger(bid)
    return bid, ledger, MatrixService(NoModel()).view(ledger)


def item(key: str, kind: str, text: str, places: tuple[str, ...] = ()) -> Item:
    return Item(key, kind, "", text, (), (), "", "matrix", places, "matrix" if places else "")


def small() -> Gathered:
    """Two requirements, one gate and two criteria of a made-up bid; two buyer documents, one heading and one table."""
    entries = (Entry("R1", item("row:r1", "requirement", "The system must report  positions\nevery 30 seconds"), "Technical; the whole proposal",
                     "3. Requirements"),
               Entry("R2", item("row:r2", "requirement", "Data must be kept for 7 years"), "no place given", ""),
               Entry("C1", item("criterion:Technical approach", "criterion", "Technical approach (60 points)"), "", "4. Evaluation"),
               Entry("C2", item("criterion:Price", "criterion", "Price (40 points)"), "", "4. Evaluation"),
               Entry("G1", item("gate:f_g1", "gate", "Bidders must hold ISO 27001"), "", "3. Requirements"))
    headings = [{"ref": "H1", "doc_no": 1, "title": "3. Requirements", "page": 2, "units": 4},
                {"ref": "H2", "doc_no": 1, "title": "4. Evaluation", "page": 3, "units": 2}]
    tables = [{"ref": "T1", "doc_no": 1, "table_id": "p3.t1", "section": "4. Evaluation", "page": 3, "rows": 2, "start": "Technical | 60",
               "all_rows": ["Technical | 60", "Price | 40"]}]
    layout = [{"fact_id": "f_s1", "category": "S", "text": "Send two copies"}, {"fact_id": "f_e1", "category": "E", "text": "Scored out of 100"}]
    return Gathered(entries, layout, [], [], headings, tables, [], {})
