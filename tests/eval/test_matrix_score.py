"""The matrix scorer matches by units: found, found outside the matrix, missed, a rule kept outside that became a row,
rows that match nothing, places, blocks and the outline."""

import pytest

from fact_extractor.eval.matrix_score import documents_of, report, score
from fact_extractor.matrix import NONE, Block, Part, Place, Row, View
from fact_extractor.matrix.service import BlockView


def row(key, units, targets, block="b"):
    return Row(key, block, 2, key, f"text {key}", tuple(units), place=Place(tuple(targets), "suggested"))


REF = {
    "documents": {"rfp": "RFP"},
    "outline": [{"id": "V1.S1", "title": "Approach", "limit": "10 pages", "cite": {"at": "rfp:t1", "quote": "x"}}],
    "blocks": [{"label": "3. Scope", "kind": "scope", "start": [{"at": "rfp:h3", "quote": "x"}]},
               {"label": "4. Terms", "kind": "contract", "start": [{"at": "rfp:h4", "quote": "x"}]}],
    "requirements": [
        {"id": "A", "block": "3. Scope", "text": "a", "cites": [{"at": "rfp:s1", "quote": "x"}], "targets": [{"to": "V1.S1"}]},
        {"id": "B", "block": "3. Scope", "text": "b", "cites": [{"at": "rfp:s2", "quote": "x"}], "targets": [{"to": "V1.S1"}]},
        {"id": "C", "block": "3. Scope", "text": "c", "cites": [{"at": "rfp:s3", "quote": "x"}], "targets": [{"to": "whole"}]},
        {"id": "D", "block": "3. Scope", "text": "d", "cites": [{"at": "rfp:s4", "quote": "x"}], "targets": [{"to": "V1.S1"}]}],
    "outside": [{"id": "E", "block": "6. Due", "text": "e", "cites": [{"at": "rfp:s5", "quote": "x"}]}],
}


def test_the_score_lists_every_kind_of_miss():
    view = View(
        docs=[], parts=[Part("Section 1", "", "Section 1", "Approach", "10 pages", 2, "t1")],
        blocks=[BlockView(Block("k3", 2, "3. Scope", "background", "h3", ("h3",)), Place((), ""), 0, False)],
        rows=[row("a", ["d2:s1"], ["Section 1"]), row("b", ["d2:s2"], ["whole"]), row("e", ["d2:s5"], ["Section 1"]),
              row("x", ["d2:s9"], ["Section 1"])],
        outside=[row("c", ["d2:s3"], [NONE])], unplaced=[], excluded=[], lost=[], calls=0, redo_calls=0, problems=[])
    docs = documents_of(REF, {"RFP": 2})
    s = score(view, REF, docs)
    assert docs == {"rfp": 2}
    assert (s.found, s.not_in_matrix, [r["id"] for r in s.missed]) == (["A", "B"], ["C"], ["D"])
    assert s.outside_in_matrix == ["E"] and [r.key for r in s.extra] == ["x"]
    assert s.place_right == ["A"] and s.place_wrong == [("B", ["Section 1"], ["whole"])]
    assert s.place_extra == {"B": ["whole"]}  # a place beyond the reference's is counted, not hidden
    assert (s.blocks_found, s.blocks_missed, s.kind_wrong) == (1, ["4. Terms"], [("3. Scope", "scope", "background")])
    assert s.parts_found == ["V1.S1"] and s.limit_wrong == []
    assert "2 of 4 have a row in the matrix" in report(s, REF)


def test_scoring_against_the_wrong_bid_names_the_missing_document():
    with pytest.raises(ValueError, match=r"RFP.*Other"):
        documents_of(REF, {"Other": 2})
