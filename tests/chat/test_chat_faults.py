"""The fault flags: what code finds at the end of a turn and logs as `fault` events (chat/faults.py). Each kind is tested firing and
not firing, as the rule alone and in whole scripted turns. No model is called."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from chatkit import ScriptedChat, call, events_of, planning, run_chat, summaries  # noqa: E402
from ledger_kit import make_ledger  # noqa: E402
from test_chat_outline_edit import WORDS, stored_plain  # noqa: E402
from test_chat_plan import records_ws  # noqa: E402

from fact_extractor.chat import ChatStore  # noqa: E402
from fact_extractor.chat.faults import KINDS, RAW_CODE, call_states, faults_of, shown, without_raw_codes  # noqa: E402
from fact_extractor.outline import Edited  # noqa: E402


def kinds(faults):
    return [f["kind"] for f in faults]


def faults_in(ledger):
    return [e for e in events_of(ledger) if e["event"] == "fault"]


def edit(cid="e1", fid="f_d1", text="Bids due March 20"):
    return call("edit_fact", cid, fact_id=fid, text=text, values_removed=True, reason="moved")


def llm(seq, chars, *, model="m", tools=(), purpose="loop", **more):
    return {"event": "llm_call", "seq": seq, "purpose": purpose, "text_chars": chars, "tool_calls": [{"name": n} for n in tools],
            **({"model": model} if model else {}), **more}


def tool(name, ok=True):
    return {"event": "tool", "name": name, "ok": ok}


def of(**kw):
    return faults_of(kw.pop("events", []), reply=kw.pop("reply", "Fine."), said=kw.pop("said", "hello"), **kw)


# ---- the rules on their own
def test_the_kinds_are_the_ones_the_rules_write():
    assert set(KINDS) == {"unbacked_refusal", "raw_code", "user_repeats", "change_not_made", "empty_reply"}


def test_an_edit_not_applied_with_no_refusal_is_flagged_and_one_with_a_refusal_or_applied_is_not():
    not_applied = {"instruction": "I2", "state": "not applied", "refused": [], "why_not": "no tool can remove S2", "unbacked": True}
    [f] = of(edits=[not_applied])
    assert f["kind"] == "unbacked_refusal" and f["instruction"] == "I2" and "no tool can remove S2" in f["detail"]
    assert of(edits=[{**not_applied, "refused": ["a part the buyer prescribes cannot be removed"], "unbacked": False}]) == []
    assert of(edits=[{**not_applied, "state": "applied", "unbacked": False}]) == []
    assert of(edits=None) == []


@pytest.mark.parametrize("code", ["[q:f_9c7fe74204]", "[o_d93366a37d]", "[d:1.2-3]"])
def test_an_internal_code_in_the_reply_is_flagged(code):
    [f] = of(reply=f"The outline {code} says so.")
    assert f["kind"] == "raw_code" and f["code"] == code and RAW_CODE.search(code)


def test_the_codes_are_taken_out_by_code_and_a_quoted_fact_becomes_a_link():
    assert without_raw_codes("The outline [o_d93366a37d] holds it, see [q:f_9c7fe74204] and [k_0123456789] [d:1.2-3].") == "The outline holds it, see [f_9c7fe74204] and."
    assert without_raw_codes("Conflict [d:0123456789] .\n  - item  [o_0123456789] two") == "Conflict.\n  - item two"
    keep = "Here [[outline:o_d93366a37d]] and [[source:d1:p1.1]] as [f_c19ae3a1b2]  spaced  as typed ."
    assert without_raw_codes(keep) == keep  # markers, links and a line with no code are left as they are
    assert not RAW_CODE.search(without_raw_codes("[q:f_aa11] [d:x] [o_00] [k_00]"))


def test_a_code_in_the_plan_steps_or_a_marker_is_not_in_the_reply_the_customer_reads():
    assert of(reply="Plan:\n1. Read [o_d93366a37d]\n\nDone.") == []
    assert of(reply="As [f_c19ae3a1b2] says.") == []  # the app shows a fact ID as a link (web/src/lib/factTokens.ts)
    assert of(reply="Here: [[outline:o_d93366a37d]] and [[source:d1:p1.1]]") == []
    assert shown("Plan:\n1. Read [f_c19ae3a1b2]\n\nDone [[table:t_1]].").strip() == "Done  ."


@pytest.mark.parametrize("said", ["You still did not fix it", "Do it again", "why was it not done ?", "I meant the other one", "I am referring to the annual report",
                                  "That's not what I asked", "it didn’t work"])
def test_a_message_that_says_the_turn_before_failed_points_at_it(said):
    [f] = of(said=said, earlier=[("t_1", "first"), ("t_2", "second")])
    assert f["kind"] == "user_repeats" and f["previous_turn_id"] == "t_2"


def test_a_message_nearly_the_same_as_an_earlier_one_points_at_that_turn():
    earlier = [("t_1", "Make an outline of the whole response."), ("t_2", "Yes, go ahead.")]
    [f] = of(said="make an outline of the whole response", earlier=earlier)
    assert f["kind"] == "user_repeats" and f["previous_turn_id"] == "t_1"


def test_a_short_answer_said_twice_a_new_question_and_a_first_message_are_not_repeats():
    assert of(said="Yes, go ahead.", earlier=[("t_1", "Yes, go ahead.")]) == []
    assert of(said="What is the due date?", earlier=[("t_1", "Make an outline of the whole response.")]) == []
    assert of(said="You still did not fix it", earlier=[]) == []


def test_changes_the_plan_listed_or_a_change_tool_that_worked_with_nothing_written_are_flagged():
    [f] = of(listed=["f_d1"], wrote=False, events=[tool("edit_fact")])
    assert f["kind"] == "change_not_made" and f["ids"] == ["f_d1"] and f["tools"] == ["edit_fact"]
    [g] = of(listed=[], wrote=False, events=[tool("edit_outline"), tool("get_outline")])
    assert g["kind"] == "change_not_made" and g["tools"] == ["edit_outline"] and g["ids"] == []


def test_a_change_that_wrote_a_failed_change_tool_and_a_turn_with_no_change_are_not_flagged():
    assert of(listed=[], wrote=True, events=[tool("edit_fact")]) == []
    assert of(listed=[], wrote=False, events=[tool("edit_fact", ok=False)]) == []
    assert of(listed=[], wrote=False, events=[tool("get_outline"), tool("search")]) == []
    assert of(events=[tool("edit_fact")]) == []  # a log read back says nothing of what was written: not judged


def test_a_reply_call_with_no_answer_is_empty_only_when_no_later_call_wrote_the_reply():
    assert of(events=[llm(2, 3, model=None), llm(3, 560, purpose="compose")]) == []  # a cut loop draft that compose replaced
    [g] = of(events=[llm(2, 0)])
    assert g["kind"] == "empty_reply" and g["seqs"] == [2] and "no later call wrote the reply" in g["detail"]
    assert of(events=[llm(2, 0, purpose="breakdown")]) == []  # not a call that writes the reply
    assert of(events=[llm(2, 0, tools=["search"])]) == []  # it asked for a tool
    assert of(events=[llm(2, 2)]) == []  # a short reply of a model that answered ("OK") is a reply


def test_a_cut_draft_is_not_an_empty_reply_and_the_page_is_told_which_calls_failed_and_which_were_replaced():
    # session s_cab25a508376, call 61: round 3 of the loop, 3 characters, no model: the stream was cut at its first piece, compose wrote the reply
    cut = llm(61, 3, model=None, cut=True)
    assert of(events=[cut]) == []  # cut on purpose: nothing came back empty
    assert of(events=[llm(2, 3, model=None, cut=True), llm(3, 0, model=None)])[0]["seqs"] == [3]  # the call after it, which gave nothing, is
    events = [cut, llm(62, 560, purpose="compose"), llm(63, 0, model=None, error="TimeoutError: x"), llm(64, 2, model=None),
              llm(65, 1, model=None, purpose="breakdown"), llm(66, 0, model=None, purpose="compose")]
    assert call_states(events) == {61: "replaced", 63: "failed", 64: "failed", 65: "failed", 66: "failed"}
    assert call_states(events[:2] + [llm(64, 2, model=None)]) == {61: "replaced", 64: "failed"}  # nothing later wrote the reply
    assert call_states([llm(2, 3, model=None), llm(3, 560, purpose="compose")]) == {2: "replaced"}  # an older log with no `cut`: the same rule as the flag


# ---- whole turns
@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


async def test_a_turn_that_went_well_logs_no_fault(ws, svc):
    await run_chat(ws, svc, ScriptedChat([edit()], ["Done."]), "Bids are due March 20")
    assert faults_in(ws) == []


async def test_a_reply_with_a_raw_code_is_stored_and_shown_without_it_so_no_fault_is_logged(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat(["Outline [o_0123456789] says March 3 [q:f_9c7fe74204]. See [d:0123456789] ."]), "When are bids due?")
    shown_text = events[-1]["message"]["text"]
    assert shown_text == "Outline says March 3 [f_9c7fe74204]. See."
    assert [m["text"] for m in ChatStore(ws.bid).messages() if m["role"] == "assistant"] == [shown_text]
    assert [e["text"] for e in events_of(ws) if e["event"] == "assistant_message"] == [shown_text]
    assert faults_in(ws) == []


async def test_the_second_message_that_says_still_flags_the_turn_before(ws, svc):
    await run_chat(ws, svc, ScriptedChat(["Bids are due March 3."]), "When are bids due?")
    await run_chat(ws, svc, ScriptedChat(["Bids are due March 3."]), "You still did not tell me the time")
    first, second = [e["turn_id"] for e in events_of(ws) if e["event"] == "user_message"]
    [f] = faults_in(ws)
    assert f["kind"] == "user_repeats" and f["turn_id"] == second and f["previous_turn_id"] == first
    assert ChatStore(ws.bid).session() == f["session_id"]


async def test_a_listed_change_nothing_made_logs_change_not_made(tmp_path, svc):
    ws = records_ws(tmp_path)
    plan = call("propose_plan", "p1", steps=["Change it", "Answer"], changes=[{"op": "edit", "id": "f_open"}])
    await run_chat(ws, svc, ScriptedChat([plan], ["It is changed."], ["It is changed."]), "The RFP due date is June 17", planning("risky"))
    [f] = faults_in(ws)
    assert f["kind"] == "change_not_made" and f["ids"] == ["f_open"]


async def test_a_reply_call_that_answered_nothing_logs_empty_reply(ws, svc):
    await run_chat(ws, svc, ScriptedChat([""], ["Bids are due March 3."]), "When are bids due?")
    assert [f["kind"] for f in faults_in(ws)] == ["empty_reply"]


class Stub:
    """Stands in for the outline package's edit_outline: an edit that changes nothing, with the refusals it is given."""

    def __init__(self, refused):
        self.refused = refused

    async def edit_outline(self, _client, _ledger, _view, *, record, words, watch=None, closed=None):
        return Edited(None, {"instruction": "I1", "words": words, "state": "not applied", "did": [], "refused": self.refused,
                             "why_not": "no tool can remove S2", "also_changed": [], "changed": False,
                             **({} if self.refused else {"unbacked": True, "untried": ["merge_parts", "move_part"]})})


class NoMatrix:
    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return None


@pytest.mark.parametrize("refused, kinds_logged", [([], ["unbacked_refusal", "change_not_made"]), (["S2 is a part the buyer prescribes"], ["change_not_made"])])
async def test_an_outline_edit_not_applied_is_unbacked_only_when_no_tool_refused(tmp_path, monkeypatch, refused, kinds_logged):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.edit_outline", Stub(refused).edit_outline)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", NoMatrix)
    ledger, _old = await stored_plain(tmp_path)
    await run_chat(ledger, summaries(), ScriptedChat([call("edit_outline", "e1", words=WORDS)], ["It could not be applied."]), "apply it")
    found = faults_in(ledger)
    assert [f["kind"] for f in found] == kinds_logged
    if not refused:
        assert found[0]["instruction"] == "I1" and "no tool can remove S2" in found[0]["detail"]
