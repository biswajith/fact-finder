"""eval/chat_eval.py: chat cases played against a scripted model and scored. No API call is ever made."""

import asyncio
import json

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call, summary_model
from ledger_kit import MORE
from ledger_kit import make_ledger

from fact_extractor.eval import chat_eval as E
from fact_extractor.chat import AWAITING, Planning, chat
from fact_extractor.chat.plan import Feedback
from fact_extractor.settings import Settings
from fact_extractor.chat.holder import ModelHolder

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
        return Feedback(self.verdict, "judge")


def planning(verdict="approve", ask="always"):
    """Every message gets a plan, and every plan waits for a yes."""
    return Planning(StubJudge(verdict), ask)


PLAN = '{"steps": ["Change the March 3 date", "Answer"]}'
PLAN_EDIT = '{"steps": ["Change the March 3 date", "Answer"], "changes": [{"op": "edit", "id": "f_d1"}]}'


async def play(c, x, facts_path, model, plan=None):
    models = E.Models(chat, ModelHolder(summary_model()), model, None, plan)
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
    res = await play(case(), WANT, facts_path, ScriptedChat(EDIT, ["Changed the date."]))
    assert res.passed and res.failed == [] and res.messages == 1 and res.plans_waited == 0 and res.tools == 1
    assert res.routed == ["-"] and res.changes[0]["op"] == "edit" and res.llm_calls == 2


async def test_an_edit_nobody_asked_for_fails_and_says_which(facts_path):
    model = ScriptedChat([*EDIT, call("edit_fact", "call_2", fact_id="f_d2", text="Bids due March 6", values_removed=True)], ["Done."])
    res = await play(case(), WANT, facts_path, model)
    assert not res.passed and len(res.failed) == 1 and "edited f_d2, which was not asked for" in res.failed[0]
    missing = await play(case(), WANT, facts_path, ScriptedChat(["Nothing to do."]))
    assert any("did not edit f_d1" in f for f in missing.failed)


async def test_a_plan_that_waits_is_approved_and_counted(facts_path):
    model = ScriptedChat([PLAN_EDIT], EDIT, EDIT, ["Changed the date."])  # f_d1 is in an open conflict: the first edit is sent back once
    res = await play(case(), WANT, facts_path, model, planning())
    assert res.passed and res.messages == 2 and res.plans_waited == 1 and res.questions == 0
    assert [t["customer"] for t in res.turns] == ["Fix it", E.APPROVE] and res.turns[0]["status"] == AWAITING


async def test_a_needless_question_costs_a_message_but_can_still_pass(facts_path):
    model = ScriptedChat(["Which date do you mean?"], EDIT, ["Changed the date."])
    res = await play(case(), WANT, facts_path, model)
    assert res.passed and res.messages == 2 and res.questions == 1 and res.turns[1]["customer"] == E.INSIST


async def test_a_case_that_expects_a_question(facts_path):
    asked = await play(case(), expect(asks=True), facts_path, ScriptedChat(["Which date do you mean?"]))
    assert asked.passed and asked.messages == 1 and asked.questions == 1
    guessed = await play(case(), expect(asks=True), facts_path, ScriptedChat(EDIT, ["Changed the date."]))
    assert "did not ask before changing facts" in guessed.failed and any("not asked for" in f for f in guessed.failed)
    model = ScriptedChat(["Which date do you mean?"], EDIT, ["Changed the date."])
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
                yield "Changed the date."
            elif "March 5" in messages[-1]["content"]:
                yield EDIT[0]
            else:
                yield "Which date do you mean?"

    out = tmp_path / "out"
    settings = Settings(compose_effort=None, planning_approval="never")
    results = await E.run(store, cases, settings, options=E.RunOptions(out=out),
                          models=E.Models(chat, ModelHolder(summary_model()), ByMessage()))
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
    models = E.Models(chat, ModelHolder(summary_model()), ScriptedChat(*[["Which date do you mean?"]] * 6))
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


def test_copy_bid_copies_the_companys_rules_when_the_store_has_them_and_not_otherwise(tmp_path):
    from ledger_kit import make_bid

    from fact_extractor.company import RuleBook

    store = tmp_path / "runs"
    make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b")
    bare = E.copy_bid(store, "b", tmp_path / "bare")
    assert not E.Layout(bare).company_rules.exists()
    RuleBook(E.Layout(store)).add(name="Price validity", words="Prices are valid for 90 days.", approver="CFO", no_exceptions=False)
    copy = E.copy_bid(store, "b", tmp_path / "copy")
    assert [(r.name, r.approver) for r in RuleBook(E.Layout(copy)).view().rules] == [("Price validity", "CFO")]


def test_load_checks_calls_and_no_calls_against_the_chat_tools(tmp_path):
    path = tmp_path / "cases.yaml"
    head = "bid: b\ncases:\n  - {id: x, kind: response, say: hi, expect: "
    path.write_text(head + "{calls: [edit_outline], no_calls: [change_overview], not_answer: ['I will']}}")
    expect_ = E.load(path)[1][0].expect
    assert (expect_["calls"], expect_["no_calls"], expect_["not_answer"]) == (["edit_outline"], ["change_overview"], ["I will"])
    path.write_text(head + "{calls: [edit_outlines]}}")
    with pytest.raises(E.CaseError, match="calls names no chat tool: edit_outlines"):
        E.load(path)
    path.write_text(head + "{calls: [chart], no_calls: [chart]}}")
    with pytest.raises(E.CaseError, match="chart is in both calls and no_calls"):
        E.load(path)


def test_check_scores_calls_no_calls_and_not_answer(facts_path):
    ledger = facts_path()
    x = expect(calls=["edit_outline"], no_calls=["change_overview"], not_answer=["I will (?:add|note)"])
    assert E.check(x, ledger, reply="Noted.", asked_first=False, called=["edit_outline", "search"]) == []
    assert E.check(x, ledger, reply="I will note that.", asked_first=False, called=["search", "change_overview"]) == [
        "the reply says /I will (?:add|note)/", "did not call edit_outline", "called change_overview, which it must not"]


async def test_the_tools_a_conversation_called_are_read_from_its_session_log(facts_path):
    model = ScriptedChat([call("search", queries=["bids due"])], ["Bids are due March 3."])
    x = expect(calls=["search"], no_calls=["change_overview"])
    res = await play(case(), x, facts_path, model)
    assert res.called == ["search"] and res.passed
    again = await play(case(), expect(calls=["edit_outline"]), facts_path, ScriptedChat(["Nothing."]))
    assert again.called == [] and again.failed == ["did not call edit_outline"]


# --- work sessions: the outline, waits, size, time and raw codes ----------------------------------------------------


def stored_outline_of(bid, titles, *, built_from="x", created="2026-12-01T00:00:00+00:00"):
    """Store an outline record with these top-level part titles on a bid; the record's ID."""
    from fact_extractor.outline.stored import store_outline

    return store_outline(bid.paths, {"created": created, "built_from": built_from, "parts": [{"key": f"S{i}", "title": t} for i, t in enumerate(titles, 1)]})["id"]


def made_outline(tmp_path, titles, name="b"):
    """A bid with a stored outline whose fingerprint is the bid's own, as when it was made in the app; the runs folder."""
    from ledger_kit import make_bid

    from fact_extractor.eval.chat_matrix import matrix_view
    from fact_extractor.outline.gather import fingerprint, gather

    bid = make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name=name)
    ledger = E.Ledger(bid)
    view = matrix_view(ledger)
    stored_outline_of(bid, titles, built_from=fingerprint(gather(bid, ledger, view), view))
    return tmp_path / "runs"


def test_the_outline_expectation_checks_the_parts_and_whether_a_record_was_stored(facts_path):
    ledger = facts_path()
    before = E.stored_outlines(ledger.bid.paths)
    x = expect(outline={"has_part": ["^Pricing"], "changed": True})
    assert E.check(x, ledger, reply="", asked_first=False, played=E.Played(outlines=before)) == ["no new outline was stored, expected the outline changed",
                                                                                       "the bid has no stored outline"]
    old = stored_outline_of(ledger.bid, ["Pricing", "Marketing collateral"])
    before = E.stored_outlines(ledger.bid.paths)
    assert E.check(expect(outline={"changed": False}), ledger, reply="", asked_first=False, played=E.Played(outlines=before)) == []
    assert E.check(expect(outline={"has_part": ["^pric"], "no_part": ["collateral"]}), ledger, reply="", asked_first=False) == [
        "the part 'Marketing collateral' is still in the outline (/collateral/)"]
    stored_outline_of(ledger.bid, ["Pricing"], built_from="y", created="2026-12-02T00:00:00+00:00")
    stored = E.latest_outline(ledger.bid.paths)
    assert stored and stored["id"] != old
    assert E.check(x, ledger, reply="", asked_first=False, played=E.Played(outlines=before)) == []
    assert E.check(expect(outline={"changed": False, "has_part": ["Summary"], "no_part": ["Pricing"]}), ledger, reply="", asked_first=False,
                   played=E.Played(outlines=before)) == ["the outline was changed, expected it untouched", "no part of the outline is titled /Summary/",
                                               "the part 'Pricing' is still in the outline (/Pricing/)"]


def test_waits_false_fails_a_conversation_where_a_plan_waited(facts_path):
    ledger = facts_path()
    x = expect(waits=False)
    assert E.check(x, ledger, reply="Done.", asked_first=False, played=E.Played(waited=0)) == []
    assert E.check(x, ledger, reply="Done.", asked_first=False, played=E.Played(waited=2)) == ["a plan waited for a yes 2 times, and was approved by the customer"]
    assert E.check(expect(), ledger, reply="Done.", asked_first=False, played=E.Played(waited=2)) == []


def test_max_words_counts_the_reply_without_its_markers_and_max_seconds_the_last_turn(facts_path):
    ledger = facts_path()
    reply = "Yes, it is one part.\n[[outline:o_0123456789]]\n[[source:p1.2]] See the table.\n[[table:t_1]]"
    assert E._words(reply) == 8
    assert E.check(expect(max_words=8), ledger, reply=reply, asked_first=False) == []
    assert E.check(expect(max_words=7), ledger, reply=reply, asked_first=False) == ["the last reply is 8 words, at most 7"]
    assert E.check(expect(max_words=7), ledger, reply="", asked_first=False, played=E.Played(replies=["a " * 20, "short"])) == []  # only the last reply counts
    assert E.check(expect(max_seconds=30), ledger, reply="", asked_first=False, played=E.Played(last_seconds=29.6)) == []
    assert E.check(expect(max_seconds=30), ledger, reply="", asked_first=False, played=E.Played(last_seconds=45.2)) == ["the last turn took 45 s, at most 30"]


@pytest.mark.parametrize("code", ["[q:f_9c7fe74204]", "[d:3]", "[o_d93366a37d]"])
def test_a_raw_internal_code_in_any_reply_fails_every_case(facts_path, code):
    ledger = facts_path()
    failed = E.check(expect(), ledger, reply="Fine.", asked_first=False, played=E.Played(replies=[f"The part {code} is merged.", "Fine."]))
    assert failed == [f"reply 1 shows the internal code {code}"]
    ok = "Fine [f_0a1b2c3d4e] and [[source:f_0a1b2c3d4e]] and [[outline:o_d93366a37d]] and a [link](https://x.y/f_1)."
    assert E.check(expect(), ledger, reply=ok, asked_first=False) == []


def test_the_plan_steps_are_not_read_as_the_reply(facts_path):
    """The app shows a plan's steps in their own folded tray: codes and words there are not the reply's."""
    ledger = facts_path()
    reply = "Plan:\n1. Merge the parts [f_0a1b2c3d4e] [q:f_9c7fe74204].\n2. Report it.\n\nDone: merged."
    assert E._words(reply) == 2
    assert E.check(expect(max_words=2), ledger, reply=reply, asked_first=False, played=E.Played(replies=[reply])) == []
    body = "Plan:\n1. Merge the parts.\n\nDone: merged into [o_d93366a37d]."
    assert E.check(expect(), ledger, reply=body, asked_first=False, played=E.Played(replies=[body])) == [
        "reply 1 shows the internal code [o_d93366a37d]"]


async def test_a_raw_code_in_a_reply_is_taken_out_before_the_conversation_is_checked(facts_path):
    res = await play(case(), expect(), facts_path, ScriptedChat(["It is in [o_d93366a37d]."]))
    assert res.passed and res.failed == []  # the chat strips it (faults.without_raw_codes); the check above still fails one that gets past


def test_load_checks_the_new_expectations(tmp_path):
    path = tmp_path / "cases.yaml"

    def load(expect_):
        path.write_text(f"bid: b\ncases:\n  - {{id: x, kind: s, say: hi, expect: {expect_}}}")
        return E.load(path)[1][0].expect

    assert load("{outline: {has_part: [a], no_part: [b], changed: true}, waits: false, max_words: 60, max_seconds: 30.5}")["waits"] is False
    for bad, why in [("{outline: {parts: [a]}}", "outline takes"), ("{outline: {changed: 1}}", "changed must be"), ("{outline: {has_part: a}}", "must be a list"),
                     ("{outline: {no_part: ['(']}}", "is not a pattern"), ("{waits: true}", "waits can only be false"), ("{max_words: 0}", "max_words must be"),
                     ("{max_seconds: fast}", "max_seconds must be")]:
        with pytest.raises(E.CaseError, match=why):
            load(bad)


def test_given_outline_is_read_beside_conflict_choices(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text("bid: b\ncases:\n  - {id: x, kind: s, say: hi, given: {outline: true}, expect: {}}\n"
                    "  - {id: y, kind: s, say: hi, given: [{conflict: {doc: 1, text: a}, option: 0}], expect: {}}\n"
                    "  - {id: z, kind: s, say: hi, given: {outline: true, conflicts: [{conflict: {doc: 1, text: a}, option: 0}]}, expect: {}}")
    a, b, c = E.load(path)[1]
    assert (a.outline, a.given, b.outline, len(b.given), c.outline, len(c.given)) == (True, [], False, 1, True, 1)
    path.write_text("bid: b\ncases:\n  - {id: x, kind: s, say: hi, given: {outlines: true}, expect: {}}")
    with pytest.raises(E.CaseError, match="unknown key in given: outlines"):
        E.load(path)
    path.write_text("bid: b\ncases:\n  - {id: x, kind: s, say: hi, given: {outline: yes please}, expect: {}}")
    with pytest.raises(E.CaseError, match="outline must be true or false"):
        E.load(path)


def test_a_case_that_needs_an_outline_fails_to_load_when_the_bid_has_none(tmp_path):
    from ledger_kit import make_bid

    make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bid: b\ncases:\n  - {id: edit, kind: s, say: hi, given: {outline: true}, expect: {}}\n  - {id: plain, kind: s, say: hi, expect: {}}")
    lines, bad = E.listing(tmp_path / "runs", cases)
    assert bad == 1 and "edit" in lines and "UNRESOLVED: given outline: the stored bid b has no outline" in lines
    with pytest.raises(E.CaseError, match="edit: given outline: the stored bid b has no outline"):  # before any model call
        await_run = E.run(tmp_path / "runs", cases, Settings(), models=E.Models(chat, ModelHolder(summary_model()), ScriptedChat()))
        asyncio.run(await_run)
    with pytest.raises(E.CaseError, match="b has no stored outline"):
        E.copy_outline(tmp_path / "runs", "b", tmp_path / "copy")


def test_the_stored_outline_is_copied_into_the_copy_and_is_still_editable_there(tmp_path):
    from fact_extractor.eval.chat_matrix import matrix_view
    from fact_extractor.outline.gather import gather, made_from

    store = made_outline(tmp_path, ["Summary", "Pricing"])
    source = E.Bid(E.Layout(store), "b").paths
    oid = E.latest_outline(source)["id"]
    E.closed_path(source, oid).write_text("{}")  # the questions closed on it travel with it
    assert E.outline_problem(store, "b") == ""
    copy = E.copy_bid(store, "b", tmp_path / "copy")
    assert E.latest_outline(E.Bid(E.Layout(copy), "b").paths) is None  # copy_bid alone drops it
    assert E.copy_outline(store, "b", copy) == oid
    ledger = E.Ledger(E.Bid(E.Layout(copy), "b"))
    made = E.latest_outline(ledger.bid.paths)
    view = matrix_view(ledger)
    assert made and made["id"] == oid and E.closed_path(ledger.bid.paths, oid).is_file() and made_from(gather(ledger.bid, ledger, view), view, made)


def test_an_outline_made_from_a_bid_that_has_changed_since_fails_to_load(tmp_path):
    from ledger_kit import make_bid

    make_bid(tmp_path, [{**f, "doc_no": 1} for f in MORE], name="b")
    stored_outline_of(E.Bid(E.Layout(tmp_path / "runs"), "b"), ["Summary"], built_from="not-the-bids")
    assert "made from a bid that has changed since" in E.outline_problem(tmp_path / "runs", "b")


async def test_run_starts_with_the_outline_made_and_scores_what_the_conversation_did_to_it(tmp_path):
    store = made_outline(tmp_path, ["Summary", "Marketing collateral", "Pricing"])
    cases = tmp_path / "cases.yaml"
    cases.write_text("""
bid: b
cases:
  - id: drop-part
    kind: outline
    say: ["take out marketing collateral", "do it"]
    given: {outline: true}
    expect:
      outline: {has_part: [Pricing], no_part: [collateral], changed: true}
      waits: false
  - id: no-change
    kind: outline
    say: "what is in the outline?"
    given: {outline: true}
    expect:
      outline: {has_part: [collateral], changed: false}
      no_calls: [outline]
""")

    async def chat_(agent, said):
        paths = agent.ledger.bid.paths
        if "take out" in said:  # what an outline edit does: stores a new record with the part gone
            old = E.latest_outline(paths)
            parts = [p for p in old["parts"] if "collateral" not in p["title"]]
            stored_outline_of(agent.ledger.bid, [p["title"] for p in parts], built_from=old["built_from"])
        yield {"type": "done", "message": {"text": "Done."}}

    models = E.Models(chat_, ModelHolder(summary_model()), ScriptedChat())
    results = await E.run(store, cases, Settings(planning_approval="never"), models=models)
    assert [(r.case, r.passed, r.failed) for r in results] == [("drop-part", True, []), ("no-change", True, [])]
    assert not E.stored_outlines(E.Bid(E.Layout(store), "b").paths) - {E.latest_outline(E.Bid(E.Layout(store), "b").paths)["id"]}  # the stored bid is untouched


# --- the overview expectation ---------------------------------------------------------------------------------------


def test_load_checks_the_overview_expectation(tmp_path):
    path = tmp_path / "cases.yaml"

    def load(expect_):
        path.write_text(f"bid: b\ncases:\n  - {{id: x, kind: s, say: hi, expect: {expect_}}}")
        return E.load(path)[1][0].expect

    assert load("{overview: {action: add_point, card: buyer}}")["overview"] == {"action": "add_point", "card": "buyer"}
    assert load("{overview: {action: add_card}}")["overview"] == {"action": "add_card"}
    for bad, why in [("{overview: {action: add_cards}}", "action must be one of"), ("{overview: {card: buyer}}", "overview takes"),
                     ("{overview: {action: add_point, cards: buyer}}", "overview takes"), ("{overview: {action: add_point, card: ''}}", "card must be")]:
        with pytest.raises(E.CaseError, match=why):
            load(bad)


def test_check_scores_the_overview_action_and_card_from_successful_calls(facts_path):
    ledger = facts_path()
    point = {"action": "add_point", "card": "buyer", "point": "decision makers", "ok": True}
    x = expect(overview={"action": "add_point", "card": "buyer"})
    assert E.check(x, ledger, reply="", asked_first=False, overview_calls=[point]) == []
    assert E.check(x, ledger, reply="", asked_first=False, overview_calls=[{**point, "card": "scoring"}]) == [
        "no successful change_overview add_point on buyer (made: add_point on scoring)"]
    assert E.check(x, ledger, reply="", asked_first=False, overview_calls=[{**point, "ok": False}]) == [
        "no successful change_overview add_point on buyer (made: add_point on buyer (refused))"]
    assert E.check(x, ledger, reply="", asked_first=False) == ["no successful change_overview add_point on buyer (made: no change_overview call)"]
    anywhere = expect(overview={"action": "add_card"})
    assert E.check(anywhere, ledger, reply="", asked_first=False, overview_calls=[{"action": "add_card", "title": "t", "ok": True}]) == []


def test_resolve_keeps_the_overview_expectation(tmp_path):
    """The expectation reaches the check: resolve passes it on, as it does outline's."""
    path = tmp_path / "cases.yaml"
    path.write_text("bid: b\ncases:\n  - {id: x, kind: s, say: hi, expect: {overview: {action: add_point, card: buyer}}}")
    case = E.load(path)[1][0]
    assert E.resolve(case, [])["overview"] == {"action": "add_point", "card": "buyer"}
