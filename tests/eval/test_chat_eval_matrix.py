"""The chat eval's matrix checks: naming a row, and scoring what a conversation did to the rows. Offline: the bid is the
one the matrix tests read and draft with a scripted model (tests/bid/test_matrix.py)."""

import sys
from pathlib import Path

import pytest

from fact_extractor.eval import chat_eval as E
from fact_extractor.eval.chat_matrix import check_matrix, locate_row, matrix_view
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.matrix import MatrixService
from fact_extractor.matrix.decide import all_rows, decide

sys.path.insert(0, str(Path(__file__).parents[1] / "bid"))
from test_matrix import read_bid  # noqa: E402


@pytest.fixture
async def ledger(tmp_path):
    bid, model = await read_bid(tmp_path)
    ledger = Ledger(bid)
    await MatrixService(model).draft(ledger)
    return ledger


def test_a_row_is_named_by_its_reference_and_a_piece_of_its_text(ledger):
    rows = all_rows(matrix_view(ledger))
    row = next(r for r in rows if r.ref == "3. Requirements")
    assert locate_row(rows, {"ref": "3. Requirements", "text": row.text[5:25]}) == row.key
    with pytest.raises(E.CaseError, match="0 matrix rows"):
        locate_row(rows, {"ref": "R-99"}, "c")
    with pytest.raises(E.CaseError, match="named by ref, text or both"):
        locate_row(rows, {}, "c")


def test_check_scores_each_named_row_and_any_row_not_asked_for(ledger):
    v = matrix_view(ledger)
    row, other = v.rows[0], v.rows[1]
    want = {"matrix": [{"ref": row.ref, "key": row.key, "places": ["Section 2"], "status": "confirmed", "answer": "comply",
                        "comment": ["phase"]}]}
    assert check_matrix(want, ledger) == [f"did not change matrix row {row.ref}"]
    assert check_matrix({}, ledger) == []  # nothing changed, nothing asked
    svc = MatrixService(Scripted())  # reading and deciding make no model call
    decide(svc, ledger, [{"what": "row", "key": row.key, "targets": ["Section 1", "Section 2"]},
                         {"what": "answer", "key": row.key, "answer": "partial", "comment": "Phase 2"}], source="chat")
    assert check_matrix(want, ledger) == [f"{row.ref} is also placed in {v.parts[0].key}: {v.parts[0].title}",
                                          f"{row.ref} is answered partial, not comply"]
    decide(svc, ledger, [{"what": "row", "key": row.key, "targets": ["Section 2"]},
                         {"what": "answer", "key": row.key, "answer": "comply", "comment": "Phase 2"},
                         {"what": "exclude", "key": other.key}], source="chat")
    assert check_matrix(want, ledger) == [f"changed matrix row {other.ref}: {other.text[:60]}, which was not asked for"]
    excluded = {"matrix": [*want["matrix"], {"ref": other.ref, "key": other.key, "excluded": True}]}
    assert check_matrix(excluded, ledger) == []


def test_a_matrix_decision_counts_as_a_change_for_asking_first(ledger):
    v = matrix_view(ledger)
    decide(MatrixService(Scripted()), ledger, [{"what": "exclude", "key": v.rows[0].key}], source="chat")
    assert len(E._changes(ledger)) == 1
