"""The seams the stage split made: each pure piece of a stage, tested without running the graph."""

from goldset.checks import check_candidate
from goldset.chunks import chunk_source
from goldset.config import ChunkingCfg
from goldset.coverage import _compared, _query_hits
from goldset.finalizing import hand_over_unfinished
from goldset.messages import bullets, clip, reasons
from goldset.planning import spread
from goldset.profile import profile
from goldset.schemas import Attempt, Candidate, GateResult, Item, Source, Span, Unit, Verdict
from goldset.verifying import settle

from .fakes import E


def _item(status: str = "failed", **kw: object) -> Item:
    base: dict[str, object] = {"id": "T-001", "task_id": "t", "span": Span(pointer=""), "case_type": "lookup",
                               "instruction": "i", "acceptance": [], "status": status}
    return Item.model_validate({**base, **kw})


def _attempt(**kw: object) -> Attempt:
    cand = Candidate(case_input="q", expected_output="a", evidence=[], rationale="r")
    return Attempt.model_validate({"round": 1, "by": "worker", "candidate": cand, **kw})


def test_a_budget_over_the_total_is_trimmed_from_the_largest_chunk_first() -> None:
    assert spread({"C1": 5, "C2": 3, "C3": -2}, 6) == {"C1": 3, "C2": 3, "C3": 0}
    assert spread({"C1": 1}, 6) == {"C1": 1}


def test_reasons_collect_checks_gate_and_adjudicator_from_the_last_attempt() -> None:
    gate = GateResult(scores={}, outcome="fail", failing=["grounded: p=0.10"])
    verdict = Verdict(decision="reject", reasons=["wrong"], fix_instructions="narrow it", corrected=None)
    item = _item(history=[_attempt(check_errors=["old"]), _attempt(check_errors=["no evidence given"], gate=gate, verdict=verdict)])
    assert reasons(item) == ["no evidence given", "gate grounded: p=0.10", "adjudicator: wrong", "adjudicator fix: narrow it"]
    assert reasons(_item()) == []
    assert bullets(["a", "b"]) == "- a\n- b" and clip("x" * 10, 4) == "xxxx ..."


def test_settle_accepts_and_fails_on_the_gate_and_returns_the_unsure() -> None:
    def gated(outcome: str) -> Item:
        return _item("verify", history=[_attempt(gate=GateResult(scores={}, outcome=outcome))])  # type: ignore[arg-type]

    passed, failed, unsure = gated("pass"), gated("fail"), gated("unsure")
    assert settle([passed, failed, unsure]) == [unsure]
    assert (passed.status, passed.history[-1].outcome) == ("accepted", "accepted")
    assert (failed.status, failed.history[-1].outcome) == ("failed", "failed")
    assert unsure.status == "verify"


def test_items_still_open_when_the_rounds_run_out_go_to_a_human() -> None:
    open_, done = _item("pending"), _item("accepted", id="T-002")
    hand_over_unfinished({"a": open_, "b": done})
    assert open_.status == "needs_human" and open_.note and open_.note.startswith("still pending when rounds ran out")
    assert done.status == "accepted"


def test_a_query_tests_the_fields_it_names_and_the_values_it_compares() -> None:
    assert _compared("orders[?status=='CAN'&&`0`==discount_pct]") == {("status", "CAN"), ("discount_pct", "0")}
    units = [Unit(id="path:/o/*/status", kind="path", pattern="/o/*/status", example="/o/0/status", chunk_id="C1"),
             Unit(id="value:/o/*/status=\"CAN\"", kind="value", pattern="/o/*/status", value='"CAN"', example="/o/0/status", chunk_id="C1"),
             Unit(id="value:/o/*/status=\"DLV\"", kind="value", pattern="/o/*/status", value='"DLV"', example="/o/1/status", chunk_id="C1"),
             Unit(id="path:/o/*/total", kind="path", pattern="/o/*/total", example="/o/0/total", chunk_id="C1")]
    assert _query_hits("length(o[?status=='CAN'])", units) == {"path:/o/*/status", 'value:/o/*/status="CAN"'}


def test_a_missing_key_is_reported_at_the_array_index_of_the_object_that_lacks_it() -> None:
    stats = profile({"rows": [{"a": 1}, 7, {"a": 2, "b": 3}]})
    assert stats["/rows/*/b"].missing == 1 and stats["/rows/*/b"].missing_example == "/rows/0"
    assert stats["/rows/*/b"].parents == 2


def test_json_siblings_are_packed_and_an_oversized_array_is_cut_into_runs() -> None:
    data = {"small": {"a": 1, "b": 2}, "big": {"x": list(range(10))}, "tail": {"c": 3}}
    src = Source(id="d.json", kind="json", text="", data=data)
    groups = [c.pointers for c in chunk_source(src, ChunkingCfg(json_max_leaves=5))]
    assert groups == [["/small"], ["/big/x/0", "/big/x/1", "/big/x/2", "/big/x/3", "/big/x/4"],
                      ["/big/x/5", "/big/x/6", "/big/x/7", "/big/x/8", "/big/x/9"], ["/tail"]]


def test_the_checks_judge_a_query_against_the_data_and_a_quote_against_the_text() -> None:
    src = Source(id="d.json", kind="json", text="", data={"orders": [{"s": "A"}, {"s": "B"}]})
    item = _item(aggregate=True)
    task = _task()
    cand = Candidate(case_input="how many?", expected_output="2", evidence=[E(query="length(orders)", result="2")], rationale="r")
    assert check_candidate(cand, item, task, source=src, accepted_inputs=[]) == []
    wrong = cand.model_copy(update={"evidence": [E(query="length(orders)", result="3")]})
    assert "query result mismatch" in check_candidate(wrong, item, task, source=src, accepted_inputs=[])[0]


def _task():  # noqa: ANN202
    from goldset.schemas import Task

    return Task(id="t", prompt_id="p", source_id="d.json")
