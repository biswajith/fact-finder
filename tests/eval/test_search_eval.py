"""eval/search_eval.py: where the facts a question needs land in the chat's search, by variant. The embedder is a stand-in that
puts words of one meaning on one axis; no model is called."""

import re

import pytest
from ledger_kit import cite, fact, make_bid

from fact_extractor.chat.points import DocInfo
from fact_extractor.eval import search_eval as S
from fact_extractor.eval.chat_eval import CaseError
from fact_extractor.store import Layout

AXES = {"contract": 0, "value": 0, "worth": 0, "arr": 0, "price": 0, "deadline": 1, "due": 1, "date": 1}


class Meaning:
    """A stand-in embedder: a text's vector counts its words on each meaning axis, plus one axis for everything else."""

    model, dimensions = "stand-in", 4

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts):
        self.calls.append(list(texts))
        out = []
        for t in texts:
            v = [0.0] * 4
            for w in re.findall(r"[a-z]+", t.lower()):
                v[AXES.get(w, 3)] += 1.0 if w in AXES else 0.1
            out.append(v)
        return out


def doc_fact(fid, text, section="S", doc_no=1):
    return {**fact(fid, "C", text, [cite("p1." + fid[-1], 1, text, section)]), "doc_no": doc_no}


FACTS = [
    doc_fact("f_arr", "The target ARR is $168,000."),
    doc_fact("f_due", "Proposals are due 2026-06-10."),
    doc_fact("f_m1", "Requirement M-1: the solution is hosted in the US."),
    doc_fact("f_m10", "Requirement M-10: the vendor reports monthly."),
    doc_fact("f_desk", "The vendor runs a helpdesk around the clock."),
]

GOLD = """
bid: b1
questions:
  - id: q-value
    kind: lookup
    question: "What is the contract value?"
    why: "worded otherwise"
    needs:
      - {doc: 1, text: "target ARR"}
  - id: q-m1
    kind: lookup
    question: "What does M-1 ask?"
    why: "an ID"
    needs:
      - {doc: 1, text: "Requirement M-1:"}
"""


@pytest.fixture
def gold(tmp_path):
    path = tmp_path / "gold.yaml"
    path.write_text(GOLD, encoding="utf-8")
    return path


# --- the exact-term step ----------------------------------------------------------------------------


def test_exact_terms_are_ids_section_numbers_numbers_and_quoted_phrases():
    assert S.exact_terms("What does M-1 say, and T-4?") == ["M-1", "T-4"]
    assert S.exact_terms("Read section 3.17 again") == ["3.17"]
    assert S.exact_terms('Where is the "livable wage" rate of 17.60 and 180 days?') == ["livable wage", "17.60", "180"]
    assert S.exact_terms("Which 9 of the 2024-06-10 items?") == []  # one digit is no term; a date's parts are not numbers


def test_a_term_is_found_as_written_not_inside_a_longer_one():
    assert S.has_term("Requirement M-1: hosted", "M-1")
    assert not S.has_term("Requirement M-10: reports", "M-1")
    assert not S.has_term("2040 users", "40")
    assert S.has_term("Users: 40", "40")
    assert not S.has_term("section 3.17.1", "3.17")
    assert S.has_term("The Livable Wage is reset", "livable wage")


def test_facts_with_an_exact_term_come_first_in_their_order_and_the_rest_keep_theirs():
    body = {"a": "plain", "b": "holds M-1", "c": "also M-1 here", "d": "plain too"}
    assert S.guarded(["a", "b", "d", "c"], ["M-1"], body) == ["b", "c", "a", "d"]
    assert S.guarded(["a", "b"], [], body) == ["a", "b"]
    assert S.guarded(["a", "b"], ["M-1"], {"a": "none", "b": "none"}) == ["a", "b"]


# --- the fusion, the fact line ----------------------------------------------------------------------


def test_a_rank_by_meaning_counts_the_weight_times_a_word_rank():
    position = {"a": 0, "b": 1}
    assert S.fused(["a", "b"], ["b", "a"], weight=1.0, position=position) == ["a", "b"]  # equal: the bid's order
    assert S.fused(["a", "b"], ["b", "a"], weight=2.0, position=position) == ["b", "a"]
    assert S.fused(["a"], ["c", "a"], weight=2.0, position={"a": 0, "c": 1}) == ["a", "c"]  # in both beats in one
    assert S.fused([], ["c"], weight=2.0, position={"c": 0}) == ["c"]  # found only by meaning still gets in


def test_the_rich_line_holds_the_section_the_document_type_and_who_spoke():
    f = doc_fact("f_x", "We will not migrate in May.", "5. Timing", doc_no=3)
    f["playbook"] = "call-transcript"
    f["key"] = "timing.migration"
    f["citations"][0].update(speaker="Elena", side="buyer")
    line = S.rich_line((None, f), {3: DocInfo("call.pdf", "call-transcript")})
    assert line == "We will not migrate in May. (timing migration) [5. Timing; call transcript, Elena (buyer) speaking]"
    assert S.rich_line((None, doc_fact("f_y", "Plain.", "")), {}) == "Plain."


def test_near_keeps_the_best_top_facts_above_the_floor():
    import numpy as np

    matrix = np.array([[1, 0], [0.8, 0.6], [0, 1]], dtype=np.float32)
    near = S.near_of(["a", "b", "c"], matrix, np.array([[1, 0]], dtype=np.float32), top=2)
    assert near == [{"a": 1, "b": 2}]
    assert S.near_of(["a", "b", "c"], matrix, np.array([[1, 0]], dtype=np.float32), top=1) == [{"a": 1}]


# --- the numbers --------------------------------------------------------------------------------------


def test_metrics_are_per_question_recall_the_share_with_all_in_ten_and_the_mean_reciprocal_rank():
    m = S.measure([{"a": 1, "b": 6}, {"c": 2}, {"d": None, "e": 12}])
    assert m.questions == 3
    assert m.recall_5 == pytest.approx((0.5 + 1 + 0) / 3)
    assert m.recall_10 == pytest.approx((1.0 + 1 + 0) / 3)
    assert m.all_in_10 == pytest.approx(2 / 3)
    assert m.mrr == pytest.approx((1 + 1 / 6 + 1 / 2 + 0 + 1 / 12) / 5)
    assert (m.missing, m.needed) == (1, 5)


def test_ranks_are_one_based_and_none_when_not_in_the_list():
    assert S.ranks_of(["x", "y", "z"], ["z", "q", "x"]) == {"z": 3, "q": None, "x": 1}


# --- the gold file ----------------------------------------------------------------------------------


def test_a_gold_fact_that_matches_none_or_several_fails_naming_the_question():
    def q(piece):
        return S.Question("q-one", "lookup", "?", "", [{"doc": 1, "text": piece}])

    with pytest.raises(CaseError, match="q-one: 0 facts of document 1 hold 'nothing like this'"):
        S.resolve([q("nothing like this")], FACTS)
    with pytest.raises(CaseError, match="q-one: 2 facts of document 1 hold 'Requirement M-1'"):
        S.resolve([q("Requirement M-1")], FACTS)  # M-1 and M-10
    assert S.resolve([q("Requirement M-1:")], FACTS) == {"q-one": ["f_m1"]}


def test_a_gold_file_with_an_unknown_key_or_a_repeated_id_is_refused(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("bid: b1\nquestions:\n  - {id: a, question: x, needs: [{doc: 1, text: y}], extra: 1}\n", encoding="utf-8")
    with pytest.raises(CaseError, match="a: unknown key extra"):
        S.load(path)
    path.write_text("bid: b1\nquestions:\n  - {id: a, question: x, needs: [{doc: 1, text: y}]}\n"
                    "  - {id: a, question: x, needs: [{doc: 1, text: y}]}\n", encoding="utf-8")
    with pytest.raises(CaseError, match="two questions are named a"):
        S.load(path)


# --- a run ------------------------------------------------------------------------------------------


async def test_without_an_embedder_only_the_words_run_and_the_report_says_so(tmp_path, gold):
    make_bid(tmp_path, FACTS, runs=tmp_path / "runs")
    report = await S.run(tmp_path / "runs", gold, None)
    assert report.variants == ["words"]
    assert report.skipped == list(S.MEANING_VARIANTS)
    assert report.embedded == 0
    assert report.ranks["words"]["q-m1"] == {"f_m1": 1}
    assert "Skipped (no embedding key)" in S.report_text(report)


async def test_with_an_embedder_every_variant_runs_the_store_is_untouched_and_the_embedded_texts_are_counted(tmp_path, gold):
    make_bid(tmp_path, FACTS, runs=tmp_path / "runs")
    before = sorted(p.relative_to(tmp_path) for p in (tmp_path / "runs").rglob("*"))
    embedder = Meaning()
    report = await S.run(tmp_path / "runs", gold, embedder)
    assert report.variants == list(S.VARIANTS)
    assert report.ranks["words"]["q-value"]["f_arr"] != 1  # words alone do not put it first
    assert report.ranks["meaning"]["q-value"]["f_arr"] == 1
    assert report.ranks["current"]["q-value"]["f_arr"] == 1
    assert report.ranks["rich"]["q-value"]["f_arr"] == 1
    assert report.ranks["rich"]["q-m1"]["f_m1"] == 1 and report.ranks["rich-noguard"]["q-m1"]["f_m1"] is not None
    assert report.embedded == sum(len(c) for c in embedder.calls) == len(FACTS) * 2 + 2 * 2  # current lines, rich lines, queries twice
    assert sorted(p.relative_to(tmp_path) for p in (tmp_path / "runs").rglob("*")) == before  # no vectors file in the real bid
    text = S.report_text(report)
    assert "rich-noguard" in text and f"{report.embedded}" in text
    assert set(S.as_json(report)["metrics"]) == set(S.VARIANTS)
    assert Layout(tmp_path / "runs")  # the store is still there


async def test_the_guard_puts_the_fact_with_the_asked_id_first_when_meaning_would_not(tmp_path):
    gold = tmp_path / "g.yaml"
    gold.write_text("bid: b1\nquestions:\n  - {id: q, question: 'contract value price M-10', needs: [{doc: 1, text: 'M-10'}]}\n",
                    encoding="utf-8")
    make_bid(tmp_path, FACTS, runs=tmp_path / "runs")
    report = await S.run(tmp_path / "runs", gold, Meaning(), options=S.Options(weight=50.0))
    assert report.ranks["rich"]["q"]["f_m10"] == 1
    assert report.ranks["rich-noguard"]["q"]["f_m10"] != 1  # meaning alone puts the ARR fact first
