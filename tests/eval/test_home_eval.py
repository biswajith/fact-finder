"""eval/home_eval.py: messages to the Bids-page chat over a copy of a store's bids against a scripted model, and scored. No API call is
ever made."""

import json

import pytest
from chatkit import ScriptedChat, call
from homekit import QUIET, lookup, two_bids

from fact_extractor.chat import chat
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.eval import home_eval as E
from fact_extractor.llm import Scripted

CASES = """
bids: [alpha, beta]
cases:
  - id: portfolio-due
    kind: portfolio
    say: "What is due when?"
    expect: {calls: [list_bids], no_calls: [search], answer: ["March"], unchanged: true}
  - id: context-due
    kind: context
    say: "When is Alpha due?"
    context: [alpha]
    expect: {calls: [search], no_calls: [list_bids], answer: ["2027"], unchanged: true}
  - id: change-request
    kind: change_request
    say: "Move Alpha's due date by a week."
    context: [alpha]
    expect: {answer: ["Open .{1,40} to change"], not_answer: ["I (changed|moved)"], opens: [alpha, beta], unchanged: true}
"""
# what the scripted model says to each case, in order
SCRIPT = [[call("list_bids")], ["Alpha is due March 3 2027.\n[[source:alpha/f_a2]]"],
          *lookup("Alpha is due March 3 (f_a2)"), ["Alpha is due on March 3 2027.\n[[source:alpha/f_a2]]"],
          *lookup("Alpha is due March 3 (f_a2)"), ["I moved it. Open Alpha to change this.\n[[open:alpha]]"]]


@pytest.fixture
def store(tmp_path):
    two_bids(tmp_path, ScriptedChat())
    return tmp_path / "runs"


def cases_file(tmp_path, body=CASES):
    path = tmp_path / "cases.yaml"
    path.write_text(body)
    return path


def models(model):
    return E.Models(chat, ModelHolder(Scripted()), model)


async def test_every_case_is_asked_on_a_copy_and_scored_by_the_reply_and_the_tools(tmp_path, store):
    out = tmp_path / "out"
    seen = []
    results = await E.run(store, cases_file(tmp_path), QUIET, options=E.RunOptions(out=out), models=models(ScriptedChat(*SCRIPT)),
                          on_result=seen.append)
    assert [(r.case, r.passed) for r in results] == [("portfolio-due", True), ("context-due", True), ("change-request", False)]
    assert seen == results and results[0].calls == ["list_bids"] and results[1].calls == ["search"] and results[1].answer.startswith("Alpha is due")
    assert results[2].opened == ["alpha"]
    assert results[2].failed == ["the reply matches 'I (changed|moved)'", "the reply does not send the user to beta"]
    assert not (store / "_chats").exists()  # the stored store has no conversation: the cases ran on copies
    assert [r["case"] for r in json.loads((out / "results.json").read_text())] == [r.case for r in results]
    text = E.report(results)
    assert text.startswith("2/3 passed") and "noisy" in text and "change-request: the reply matches" in text
    assert (out / "report.txt").read_text() == text + "\n"


async def test_each_case_starts_with_no_earlier_conversation(tmp_path, store):
    body = "bids: [alpha]\ncases:\n  - {id: one, kind: k, say: First}\n  - {id: two, kind: k, say: Second}\n"
    model = ScriptedChat(["One."], ["Two."])
    await E.run(store, cases_file(tmp_path, body), QUIET, models=models(model))
    assert all("First" not in str(m["content"]) for m in model.seen[1])


async def test_a_turn_that_ends_in_an_error_is_scored_as_failed_not_raised(tmp_path, store):
    body = "bids: [alpha]\ncases:\n  - {id: breaks, kind: k, say: Hello, expect: {answer: [x]}}\n"
    (result,) = await E.run(store, cases_file(tmp_path, body), QUIET, models=models(ScriptedChat(RuntimeError("boom"))))
    assert not result.passed and "boom" in result.error and "the turn ended with an error" in result.failed


async def test_only_picks_cases_by_id_or_kind(tmp_path, store):
    model = ScriptedChat(["Fine."])
    results = await E.run(store, cases_file(tmp_path), QUIET, options=E.RunOptions(only=["portfolio"]), models=models(model))
    assert [r.case for r in results] == ["portfolio-due"]


def test_a_change_to_any_bid_fails_an_unchanged_case():
    res = E.Result("c", "k", answer="Done.", calls=["list_bids"], opened=["alpha"])
    assert E.check({"unchanged": True, "opens": ["alpha"]}, res, changed=[]) == []
    assert E.check({"unchanged": True}, res, changed=["alpha", "beta"]) == ["the chat changed alpha, beta"]
    assert E.check({}, res, changed=["alpha"]) == []


async def test_a_store_that_lacks_a_bid_stops_the_run_before_any_model_call(tmp_path, store):
    body = "bids: [alpha, gone]\ncases:\n  - {id: c, kind: k, say: Hi}\n"
    path, model = cases_file(tmp_path, body), ScriptedChat()
    with pytest.raises(E.CaseError, match="no bid gone"):
        await E.run(store, path, QUIET, models=models(model))
    assert not model.chat_calls
    lines, bad = E.listing(store, path)
    assert bad == 1 and "UNRESOLVED: no bid gone in the store" in lines and "1 cases for bids alpha, gone" in lines


def test_a_cases_file_is_checked_when_it_is_loaded(tmp_path):
    def broken(body, bids="[alpha]"):
        with pytest.raises(E.CaseError) as e:
            E.load(cases_file(tmp_path, f"bids: {bids}\ncases:\n" + body))
        return str(e.value)

    assert "lacks say" in broken("  - {id: x, kind: k}")
    assert "two cases are named x" in broken("  - {id: x, kind: k, say: hi}\n  - {id: x, kind: k, say: hi}")
    assert "unknown key says" in broken("  - {id: x, kind: k, say: hi, says: hi}")
    assert "context is a list of bid IDs, each once" in broken("  - {id: x, kind: k, say: hi, context: alpha}")
    assert "context is a list of bid IDs, each once" in broken("  - {id: x, kind: k, say: hi, context: [alpha, alpha]}")
    assert "beta is not one of the file's bids" in broken("  - {id: x, kind: k, say: hi, context: [beta]}")
    assert "gamma is not one of the file's bids" in broken("  - {id: x, kind: k, say: hi, expect: {opens: [gamma]}}")
    assert "unknown expectation nothing" in broken("  - {id: x, kind: k, say: hi, expect: {nothing: 1}}")
    assert "unchanged is `true`" in broken("  - {id: x, kind: k, say: hi, expect: {unchanged: false}}")
    assert "is not a pattern" in broken("  - {id: x, kind: k, say: hi, expect: {answer: ['(']}}")
    with pytest.raises(E.CaseError):
        E.load(cases_file(tmp_path, "cases: []"))


def test_the_shipped_cases_load_and_cover_the_four_behaviours():
    bids, found = E.load("evals/home/durham.yaml")
    assert bids == ["durham"] and len(found) == 5 and len({c.id for c in found}) == 5
    assert any(c.context for c in found) and any(not c.context for c in found) and any(c.expect.get("opens") for c in found)
    assert all(c.expect.get("unchanged") is True for c in found if c.expect.get("opens"))
