"""Scoring which facts a widget picked (eval/widget_eval.py): recall over the facts it must use, precision that forgives
the borderline ones; the cases name facts by document and text. No model call."""

import pytest
from ledger_kit import MORE

from fact_extractor.eval.widget_eval import Case, WidgetCaseError, load, score

FACTS = [{**f, "doc_no": 1} for f in MORE]


def test_recall_is_over_the_facts_to_use_and_precision_forgives_the_borderline():
    case = Case("dates", "every deadline", use={"f_d1", "f_d2", "f_d3"}, borderline={"f_q1"})
    got = score(case, ["f_d1", "f_d3", "f_q1", "f_s1"], FACTS)
    assert got == {"precision": 0.75, "recall": 0.667, "missed": ["Bids due March 5"], "wrong": ["Submit by email"]}
    assert score(case, [], FACTS)["precision"] == 0.0


def test_a_case_names_its_facts_by_document_and_text(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text('bid: b1\ncases:\n  - id: dates\n    ask: "every deadline"\n    use:\n      - {doc: 1, text: "bids due march 3"}\n'
                    '    borderline:\n      - {doc: 1, text: "Due date is given"}\n', encoding="utf-8")
    bid, cases = load(path, FACTS)
    assert bid == "b1" and cases[0].use == {"f_d1"} and cases[0].borderline == {"f_q1"}
    path.write_text('bid: b1\ncases:\n  - id: dates\n    ask: "x"\n    use:\n      - {doc: 1, text: "due"}\n', encoding="utf-8")
    with pytest.raises(WidgetCaseError, match="it must be exactly one"):
        load(path, FACTS)
