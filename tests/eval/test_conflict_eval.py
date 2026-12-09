"""eval/conflict_eval.py: conflict answers played through the conflict-decision run against a scripted model and scored. No API call
is ever made."""

import json

import pytest
from chatkit import ScriptedChat, call
from ledger_kit import cite, fact, make_bid

from fact_extractor.chat import chat
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.eval import conflict_eval as E
from fact_extractor.llm import Scripted
from fact_extractor.settings import Settings

FACTS = [
    fact("f_a", "S", "Proposals are due on 3 March", [cite("p1.1", 1, "Proposals are due on 3 March.")]),
    fact("f_b", "S", "The schedule closes the bid on 10 March", [cite("p2.1", 2, "Bids close 10 March.")]),
    fact("f_c", "S", "Questions are due on 1 March", [cite("p3.1", 3, "Questions by 1 March.")]),
]
CONFLICT = {"id": "d:1", "origin": "ladder", "kind": "document", "title": "Two due dates", "description": "", "fact_ids": ["f_a", "f_b"],
            "reason": "levels disagree", "doc_id": "doc", "closed_by": "", "status": "open",
            "options": [{"label": "Use 3 March", "text": "Proposals are due on 3 March", "citation": None,
                         "changes": [{"op": "delete", "fact_id": "f_b"}]},
                        {"label": "Keep both", "text": "", "citation": None, "changes": []},
                        {"label": "Ask the buyer", "text": "", "citation": None, "changes": [], "question": True}]}
EDIT_B = call("edit_fact", "c1", fact_id="f_b", text="The schedule closes the bid on 3 March", reason="decision", values_removed=True)
SETTINGS = Settings()

CASES = """
bid: b1
cases:
  - id: words-set
    kind: own_words
    conflict: "d:1"
    text: "The schedule must say 3 March too."
    expect: {status: applied, writes: some, changed: [f_b], unchanged: [f_a, f_c]}
  - id: words-vague
    kind: own_words
    conflict: "d:1"
    text: "Sort it out."
    expect: {status: not_applied, writes: none, unchanged: [f_a, f_b]}
  - id: pick-and-note
    kind: pick_note
    conflict: "d:1"
    picks: [0]
    text: "Anything else that says 10 March follows."
    expect: {status: [applied, not_applied], changed: [f_b]}
  - id: pick-alone
    kind: pick
    conflict: "d:1"
    picks: [1]
    expect: {status: no_run, writes: none, unchanged: [f_a, f_b]}
  - id: take-back
    kind: take_back
    conflict: "d:1"
    text: "The schedule must say 3 March too."
    take_back: true
    expect: {status: applied, restored: true}
"""


@pytest.fixture
def store(tmp_path):
    make_bid(tmp_path, FACTS, [CONFLICT], name="b1")
    return tmp_path / "runs"


def cases_file(tmp_path, body=CASES):
    path = tmp_path / "cases.yaml"
    path.write_text(body)
    return path


def models(model):
    return E.Models(chat, ModelHolder(Scripted()), model)


async def test_every_case_is_answered_on_a_copy_and_scored_by_the_run(tmp_path, store):
    model = ScriptedChat([EDIT_B], ["Changed [f_b].\nAPPLIED"],  # words-set
                         ["NOT APPLIED: the words do not say what to change."],  # words-vague
                         ["Nothing else says it.\nAPPLIED"],  # pick-and-note
                         [EDIT_B], ["Changed [f_b].\nAPPLIED"])  # take-back
    out = tmp_path / "out"
    seen = []
    results = await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(out=out), models=models(model), on_result=seen.append)
    assert [(r.case, r.passed, r.status) for r in results] == [("words-set", True, "applied"), ("words-vague", True, "not_applied"),
                                                               ("pick-and-note", True, "applied"), ("pick-alone", True, "no_run"),
                                                               ("take-back", True, "applied")]
    assert seen == results and all(not r.failed and not r.error for r in results)
    assert results[0].written == ["Edited fact [f_b]: The schedule closes the bid on 3 March"] and results[1].reason.startswith("the words")
    assert not (store / "_bids" / "b1" / "ledger" / "corrections.jsonl").exists()  # the stored bid was not touched
    assert [r["case"] for r in json.loads((out / "results.json").read_text())] == [r.case for r in results]
    text = E.report(results)
    assert text.startswith("5/5 passed") and "WHAT FAILED" not in text and (out / "report.txt").read_text() == text + "\n"


async def test_a_check_that_does_not_hold_is_named(tmp_path, store):
    body = """
bid: b1
cases:
  - id: wrote-too-much
    kind: own_words
    conflict: "d:1"
    text: "The schedule must say 3 March too."
    expect: {status: not_applied, writes: none, unchanged: [f_b], values: {}}
  - id: changed-nothing
    kind: own_words
    conflict: "d:1"
    text: "Leave the schedule."
    expect: {status: applied, changed: [f_b], restored: true}
"""
    model = ScriptedChat([EDIT_B], ["Changed [f_b].\nAPPLIED"], ["Left it.\nAPPLIED"])
    first, second = await E.run(store, cases_file(tmp_path, body), SETTINGS, models=models(model))
    assert not first.passed and first.failed == ["the run ended applied, expected not_applied", "the run wrote 1 entries, expected none",
                                                 "fact f_b changed"]
    assert not second.passed and second.failed == ["fact f_b did not change", "the conflict is not open again"]
    assert "WHAT FAILED" in E.report([first, second])


async def test_a_run_that_breaks_is_scored_as_failed_not_raised(tmp_path, store):
    body = """
bid: b1
cases:
  - id: no-closing-line
    kind: own_words
    conflict: "d:1"
    text: "The schedule must say 3 March too."
    expect: {status: applied}
"""
    (result,) = await E.run(store, cases_file(tmp_path, body), SETTINGS, models=models(ScriptedChat(["Done, I think."])))
    assert not result.passed and result.status == "failed" and result.error.startswith("MALFORMED") and "the run ended failed" in result.failed[0]


async def test_only_picks_cases_by_id_or_kind(tmp_path, store):
    model = ScriptedChat(["NOT APPLIED: too vague."])
    results = await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(only=["words-vague"]), models=models(model))
    assert [r.case for r in results] == ["words-vague"]
    assert [r.case for r in await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(only=["pick"]), models=models(model))] == ["pick-alone"]


async def test_a_case_that_names_what_the_bid_lacks_stops_the_run_before_any_model_call(tmp_path, store):
    body = """
bid: b1
cases:
  - id: no-conflict
    kind: own_words
    conflict: "d:9"
    text: "Anything."
  - id: no-option
    kind: pick
    conflict: "d:1"
    picks: [7]
  - id: no-fact
    kind: own_words
    conflict: "d:1"
    text: "Anything."
    expect: {changed: [f_zzz], values: {a.b: "1"}}
"""
    path, model = cases_file(tmp_path, body), ScriptedChat()
    with pytest.raises(E.CaseError) as e:
        await E.run(store, path, SETTINGS, models=models(model))
    assert "3 of 3 cases cannot be run" in str(e.value) and "no conflict d:9" in str(e.value) and "no option 7" in str(e.value)
    assert "no fact f_zzz" in str(e.value) and "no value for key a.b" in str(e.value) and not model.chat_calls
    lines, bad = E.listing(store, path)
    assert bad == 3 and lines.count("UNRESOLVED") == 3 and "3 cases for bid b1" in lines


def test_a_cases_file_is_checked_when_it_is_loaded(tmp_path):
    def broken(body):
        with pytest.raises(E.CaseError) as e:
            E.load(cases_file(tmp_path, "bid: b1\ncases:\n" + body))
        return str(e.value)

    assert "lacks conflict" in broken("  - {id: x, kind: k, text: hi}")
    assert "two cases are named x" in broken("  - {id: x, kind: k, conflict: c, text: hi}\n  - {id: x, kind: k, conflict: c, text: hi}")
    assert "unknown key says" in broken("  - {id: x, kind: k, conflict: c, says: hi}")
    assert "picks, words or both" in broken("  - {id: x, kind: k, conflict: c}")
    assert "picks is a list of option numbers" in broken("  - {id: x, kind: k, conflict: c, picks: one}")
    assert "unknown expectation nothing" in broken("  - {id: x, kind: k, conflict: c, text: hi, expect: {nothing: 1}}")
    assert "status must be one of" in broken("  - {id: x, kind: k, conflict: c, text: hi, expect: {status: maybe}}")
    assert "writes must be one of" in broken("  - {id: x, kind: k, conflict: c, text: hi, expect: {writes: lots}}")
    with pytest.raises(E.CaseError):
        E.load(cases_file(tmp_path, "cases: []"))


def test_the_shipped_cases_load_and_cover_the_six_kinds():
    bid, found = E.load("evals/conflicts/durham.yaml")
    assert bid == "durham" and len(found) == 6 and len({c.id for c in found}) == 6
    assert any(c.take_back for c in found) and any(c.picks and c.text for c in found) and any(not c.picks for c in found)
