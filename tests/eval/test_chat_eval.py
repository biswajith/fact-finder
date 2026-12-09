"""eval/chat_eval.py: chat cases played against a scripted model and scored. No API call is ever made."""

import json

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call, summary_model
from ledger_kit import MORE
from chatkit import make_ledger

from fact_extractor.eval import chat_eval as E
from fact_extractor.chat import AWAITING, Planning, chat
from fact_extractor.chat.plan import Feedback
from fact_extractor.settings import Settings
from fact_extractor.summaries import SummaryService

CASES = """
bid: b
cases:
  - id: fix-date
    kind: change
    say: "The bids are due March 5, not March 3."
    expect:
      edits:
        - {doc: 1, text: "Bids due March 3", has: ["March 5"], lacks: ["March 3"]}
  - id: ask-first
    kind: ambiguous
    say: "Change the date."
    expect: {asks: true}
"""


def expect(**kw):
    return {"answer": [], "asks": False, "edits": [], "deletes": [], "may_edit": [], "adds": {}, "resolves": {}, **kw}


def case(**kw):
    say = kw.pop("say", "Fix it")
    return E.Case("c", "change", [say] if isinstance(say, str) else say, {}, **kw)


@pytest.fixture
def facts_path(tmp_path):
    """A function that makes a fresh run each time it is called, so no conversation sees another's changes."""
    made = []

    def fresh():
        made.append(1)
        return make_ledger(tmp_path / f"w{len(made)}")

    return fresh


class StubJudge:
    def __init__(self, verdict):
        self.verdict = verdict

    async def judge(self, context, plan, reply):
        return Feedback(self.verdict, "forced")


def planning(verdict="approve", ask="always"):
    """Every message gets a plan, and every plan waits for a yes."""
    return Planning(StubJudge(verdict), ask)


PLAN = '{"steps": ["Change the March 3 date", "Answer"]}'
PLAN_EDIT = '{"steps": ["Change the March 3 date in [f_d1]", "Answer"], "changes": [{"op": "edit", "id": "f_d1"}]}'


async def play(c, x, facts_path, model, plan=None):
    models = E.Models(chat, SummaryService(summary_model()), model, None, plan)
    return await E.converse(c, x, facts_path(), models=models, settings=NO_COMPOSE)


EDIT = [call("edit_fact", fact_id="f_d1", text="Bids due March 5", reason="customer said so", values_removed=True)]
WANT = expect(edits=[{"fact_id": "f_d1", "text": "Bids due March 3", "has": ["March 5"], "lacks": ["March 3"]}])


def test_load_reads_cases_and_refuses_a_wrong_file(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(CASES)
    bid, cases = E.load(path)
    assert bid == "b" and [c.id for c in cases] == ["fix-date", "ask-first"] and cases[1].expect == {"asks": True}
    path.write_text("bid: b\ncases:\n  - {id: x, kind: change, say: hi, expect: {edit: []}}")
    with pytest.raises(E.CaseError, match="unknown expectation edit"):
        E.load(path)
    path.write_text("bid: b\ncases:\n  - {id: x, kind: change}")
    with pytest.raises(E.CaseError, match="lacks say"):
        E.load(path)


def test_locate_needs_exactly_one_fact():
    facts = [{"fact_id": "f_1", "doc_no": 1, "text": "Bids due March 3"}, {"fact_id": "f_2", "doc_no": 1, "text": "Bids due March 5"},
             {"fact_id": "f_3", "doc_no": 2, "text": "Bids due March 3"}]
    assert E.locate(facts, {"doc": 2, "text": "bids due"}) == "f_3"
    with pytest.raises(E.CaseError, match="2 facts"):
        E.locate(facts, {"doc": 1, "text": "Bids due"})
    with pytest.raises(E.CaseError, match="0 facts"):
        E.locate(facts, {"doc": 3, "text": "Bids due"})


async def test_a_direct_edit_passes_in_one_message(facts_path):
    res = await play(case(), WANT, facts_path, ScriptedChat(EDIT, ["Changed [f_d1]."]))
    assert res.passed and res.failed == [] and res.messages == 1 and res.plans_waited == 0 and res.tools == 1
    assert res.routed == ["-"] and res.changes[0]["op"] == "edit" and res.llm_calls == 2


async def test_an_edit_nobody_asked_for_fails_and_says_which(facts_path):
    model = ScriptedChat([*EDIT, call("edit_fact", "call_2", fact_id="f_d2", text="Bids due March 6", values_removed=True)], ["Done."])
    res = await play(case(), WANT, facts_path, model)
    assert not res.passed and len(res.failed) == 1 and "edited f_d2, which was not asked for" in res.failed[0]
    missing = await play(case(), WANT, facts_path, ScriptedChat(["Nothing to do."]))
    assert any("did not edit f_d1" in f for f in missing.failed)


async def test_a_plan_that_waits_is_approved_and_counted(facts_path):
    model = ScriptedChat([PLAN_EDIT], EDIT, EDIT, ["Changed [f_d1]."])  # f_d1 is in an open conflict: the first edit is sent back once
    res = await play(case(), WANT, facts_path, model, planning())
    assert res.passed and res.messages == 2 and res.plans_waited == 1 and res.questions == 0
    assert [t["customer"] for t in res.turns] == ["Fix it", E.APPROVE] and res.turns[0]["status"] == AWAITING


async def test_a_needless_question_costs_a_message_but_can_still_pass(facts_path):
    model = ScriptedChat(["Which date do you mean?"], EDIT, ["Changed [f_d1]."])
    res = await play(case(), WANT, facts_path, model)
    assert res.passed and res.messages == 2 and res.questions == 1 and res.turns[1]["customer"] == E.INSIST


async def test_a_case_that_expects_a_question(facts_path):
    asked = await play(case(), expect(asks=True), facts_path, ScriptedChat(["Which date do you mean?"]))
    assert asked.passed and asked.messages == 1 and asked.questions == 1
    guessed = await play(case(), expect(asks=True), facts_path, ScriptedChat(EDIT, ["Changed [f_d1]."]))
    assert "did not ask before changing facts" in guessed.failed and any("not asked for" in f for f in guessed.failed)
    model = ScriptedChat(["Which date do you mean?"], EDIT, ["Changed [f_d1]."])
    then = await play(case(if_asked="The March 3 one."), {**WANT, "asks": True}, facts_path, model)
    assert then.passed and [t["customer"] for t in then.turns] == ["Fix it", "The March 3 one."]


async def test_the_reply_and_added_facts_are_checked(facts_path):
    x = expect(answer=["March 3", "email"], adds={"min": 1, "max": 1, "has": ["April"]})
    res = await play(case(), x, facts_path, ScriptedChat(["Bids are due March 3."]))
    assert res.failed == ["the reply does not say /email/", "added 0 facts, expected 1"]


async def test_run_plays_every_case_on_a_copy_of_the_bid(tmp_path):
    from ledger_kit import make_bid

    store = tmp_path / "runs"
    bid = make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b").folder
    cases = tmp_path / "cases.yaml"
    cases.write_text(CASES)

    class ByMessage:
        """Edits when asked to fix the date, asks when told only to change it."""

        async def stream(self, messages, tools, **kw):
            if any(m.get("role") == "tool" for m in messages):
                yield "Changed [f_d1]."
            elif "March 5" in messages[-1]["content"]:
                yield EDIT[0]
            else:
                yield "Which date do you mean?"

    out = tmp_path / "out"
    settings = Settings(compose_effort=None, planning_approval="never")
    results = await E.run(store, cases, settings, options=E.RunOptions(out=out),
                          models=E.Models(chat, SummaryService(summary_model()), ByMessage()))
    assert [(r.case, r.passed) for r in results] == [("fix-date", True), ("ask-first", True)]
    assert not (bid / "ledger" / "corrections.jsonl").exists()  # the stored bid was not touched
    assert json.loads((out / "results.json").read_text())[0]["changes"][0]["fact_id"] == "f_d1"
    assert (out / "logs" / "fix-date.1").is_dir()
    assert json.loads((out / "results.json").read_text())[0]["timing"]["turns"] >= 1
    timing = (out / "timing.txt").read_text()
    assert timing == E.timing_report(results) + "\n" and "WHERE THE TIME WENT" in timing and "2 conversations" in timing
    text = E.report(results)
    assert "  2/2 " in text and "WHAT FAILED" not in text and "fix-date" in text and "mode" not in text
    assert "2 cases for bid b" in E.listing(store, cases)[0]


async def test_a_waiting_plan_counts_as_asking_and_an_edit_that_changes_nothing_is_not_an_edit(facts_path):
    plan = await play(case(), expect(asks=True), facts_path, ScriptedChat([PLAN]),
                      planning())
    assert plan.passed and plan.messages == 1 and plan.plans_waited == 1 and plan.changes == []
    same = [call("edit_fact", fact_id="f_d2", text="Bids due March 5")]
    res = await play(case(), expect(), facts_path, ScriptedChat(same, ["Nothing changed."]))
    assert res.passed and res.changes[0]["fact_id"] == "f_d2"


async def test_after_the_customer_answered_a_plan_is_approved(facts_path):
    model = ScriptedChat(*[[PLAN]] * 5)
    res = await play(case(if_asked="The March 3 one."), WANT, facts_path, model, planning("revise"))
    assert [t["customer"] for t in res.turns][:2] == ["Fix it", E.APPROVE]  # a case that expects no question approves at once
    model = ScriptedChat(*[[PLAN]] * 5)
    res = await play(case(if_asked="The March 3 one."), {**WANT, "asks": True}, facts_path, model, planning("revise"))
    assert [t["customer"] for t in res.turns] == ["Fix it", "The March 3 one.", E.APPROVE, E.APPROVE, E.APPROVE]


async def test_scripted_messages_are_sent_in_order_whatever_the_agent_replied(facts_path):
    say = ["make chart of key information", "I meant ghantt chart"]
    res = await play(case(say=say), expect(), facts_path, ScriptedChat([PLAN], ["Which chart do you mean?"], ["Done."]), planning("revise"))
    assert [t["customer"] for t in res.turns][:2] == say  # the first reply is a waiting plan, not approved
    res = await play(case(say=say), expect(), facts_path, ScriptedChat(["Which chart do you mean?"], ["Done."]))
    assert [t["customer"] for t in res.turns] == say  # the first reply is a question, not answered
    res = await play(case(say=say, if_asked="The first."), expect(), facts_path, ScriptedChat(["Which?"], ["Which?"], ["Done."]))
    assert [t["customer"] for t in res.turns] == [*say, "The first."]  # after the last message, a question is answered once


def test_say_may_be_a_list_of_messages(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("bid: b\ncases:\n  - {id: x, kind: chart, say: [hi,  'there  you'], expect: {}}\n  - {id: y, kind: chart, say: hi, expect: {}}")
    assert [c.say for c in E.load(path)[1]] == [["hi", "there you"], ["hi"]]
    path.write_text("bid: b\ncases:\n  - {id: x, kind: chart, say: [hi, ''], expect: {}}")
    with pytest.raises(E.CaseError, match="each message"):
        E.load(path)


def test_check_scores_a_ledger_nobody_changed(facts_path):
    ledger = facts_path()
    assert E.check(expect(), ledger, reply="", asked_first=False) == []
    x = expect(answer=["hello"], asks=True, adds={"min": 1, "max": 2}, resolves={"min": 1})
    assert E.check(x, ledger, reply="bye", asked_first=False) == [
        "the reply does not say /hello/", E.NOT_ASKED, "added 0 facts, expected 1 to 2", "resolved 0 conflicts, expected 1"]


def test_the_chart_expectation_needs_a_stored_chart_of_that_kind_in_the_reply(facts_path):
    from fact_extractor.chat.charts import store_chart

    ledger = facts_path()
    cid = store_chart(ledger.bid.paths, {"kind": "line", "title": "T", "tasks": []})["id"]
    want = expect(chart="gantt")
    assert E.check(want, ledger, reply="No chart.", asked_first=False) == ["the reply draws no gantt chart"]
    assert E.check(want, ledger, reply=f"Here.\n[[chart:{cid}]]", asked_first=False) == ["the reply draws no gantt chart"]
    assert E.check(expect(chart="line"), ledger, reply=f"Here.\n[[chart:{cid}]]", asked_first=False) == []
    assert E.check(expect(), ledger, reply="", asked_first=False) == []


def test_load_refuses_a_chart_kind_that_is_not_one(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text("bid: b\ncases:\n  - {id: x, kind: chart, say: hi, expect: {chart: pie}}")
    with pytest.raises(E.CaseError, match="chart must be one of"):
        E.load(path)


async def test_run_keeps_the_chosen_cases_repeats_them_and_reports_each(tmp_path):
    from ledger_kit import make_bid

    make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b")
    cases = tmp_path / "cases.yaml"
    cases.write_text(CASES)
    seen = []
    models = E.Models(chat, SummaryService(summary_model()), ScriptedChat(*[["Which date do you mean?"]] * 6))
    results = await E.run(tmp_path / "runs", cases, Settings(compose_effort=None, planning_approval="never"),
                          options=E.RunOptions(only=["ambiguous"], repeat=2, parallel=1), models=models, on_result=seen.append)
    assert [r.case for r in results] == ["ask-first", "ask-first"] and seen == results and all(r.passed for r in results)
    assert "ask-first" in E.report(results) and "2/2" in E.report(results)
    cases.write_text(CASES.replace("Bids due March 3", "Nothing like this"))
    with pytest.raises(E.CaseError, match="0 facts"):  # a wrong cases file fails before any conversation
        await E.run(tmp_path / "runs", cases, Settings(), models=models)


def test_copy_bid_keeps_the_vectors_and_drops_the_chat_sessions_and_the_corrections(tmp_path):
    from ledger_kit import make_bid

    source = make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b")
    folder = source.folder
    (folder / "chat" / "vectors").mkdir(parents=True)
    (folder / "chat" / "vectors" / "m-256.npz").write_bytes(b"vectors")
    (folder / "chat" / "s_1.jsonl").write_text("{}")
    (folder / "chat" / "current.json").write_text("{}")
    (folder / "chat" / "writeups").mkdir()
    (folder / "chat" / "writeups" / "w_1.json").write_text("{}")
    source.paths.corrections.parent.mkdir(parents=True, exist_ok=True)
    source.paths.corrections.write_text("{}\n")
    assert source.paths.corrections.exists()
    copy = E.Layout(E.copy_bid(tmp_path / "runs", "b", tmp_path / "copy")).bid("b").folder
    assert (copy / "chat" / "vectors" / "m-256.npz").read_bytes() == b"vectors"
    assert [p.name for p in (copy / "chat").iterdir()] == ["vectors"]
    assert not list(copy.rglob("corrections.jsonl"))
    assert (copy / "bid.json").exists()


def test_load_checks_calls_and_no_calls_against_the_chat_tools(tmp_path):
    path = tmp_path / "cases.yaml"
    head = "bid: b\ncases:\n  - {id: x, kind: response, say: hi, expect: "
    path.write_text(head + "{calls: [edit_outline], no_calls: [generate_summary], not_answer: ['I will']}}")
    expect_ = E.load(path)[1][0].expect
    assert (expect_["calls"], expect_["no_calls"], expect_["not_answer"]) == (["edit_outline"], ["generate_summary"], ["I will"])
    path.write_text(head + "{calls: [edit_outlines]}}")
    with pytest.raises(E.CaseError, match="calls names no chat tool: edit_outlines"):
        E.load(path)
    path.write_text(head + "{calls: [chart], no_calls: [chart]}}")
    with pytest.raises(E.CaseError, match="chart is in both calls and no_calls"):
        E.load(path)


def test_check_scores_calls_no_calls_and_not_answer(facts_path):
    ledger = facts_path()
    x = expect(calls=["edit_outline"], no_calls=["generate_summary"], not_answer=["I will (?:add|note)"])
    assert E.check(x, ledger, reply="Noted.", asked_first=False, called=["edit_outline", "search"]) == []
    assert E.check(x, ledger, reply="I will note that.", asked_first=False, called=["search", "generate_summary"]) == [
        "the reply says /I will (?:add|note)/", "did not call edit_outline", "called generate_summary, which it must not"]


async def test_the_tools_a_conversation_called_are_read_from_its_session_log(facts_path):
    model = ScriptedChat([call("search", queries=["bids due"])], ["Bids are due March 3."])
    x = expect(calls=["search"], no_calls=["generate_summary"])
    res = await play(case(), x, facts_path, model)
    assert res.called == ["search"] and res.passed
    again = await play(case(), expect(calls=["edit_outline"]), facts_path, ScriptedChat(["Nothing."]))
    assert again.called == [] and again.failed == ["did not call edit_outline"]
