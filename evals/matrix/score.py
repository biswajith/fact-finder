"""Score a bid's stored matrix against a reference set. Reads what the model answered (answers/matrix.json) and the
ledger; asks no model.

    OPENAI_API_KEY= python evals/matrix/score.py <runs folder> <bid> evals/matrix/caldera.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.eval.matrix_score import documents_of, report, score
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.matrix import MatrixService
from fact_extractor.store import Layout


def main(runs: str, bid_id: str, ref_path: str) -> None:
    ref = json.loads(Path(ref_path).read_text())
    bid = Bid(Layout(Path(runs)), bid_id)
    docs = documents_of(ref, {d.doc_id: d.no for d in bid.manifest().documents})
    view = MatrixService(Scripted()).view(Ledger(bid))  # a view reads only what is stored
    print(report(score(view, ref, docs), ref))


if __name__ == "__main__":
    main(*sys.argv[1:4])
