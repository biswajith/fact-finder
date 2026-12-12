"""The chat's speed changes (DECISIONS 9.26): a one-step plan its lookups answer is written by compose at once; after the last
step is ticked compose writes the reply with no draft round; every call logs its time to the first token. The chat model is
scripted; no model is called."""

import json

from chatkit import ScriptedChat, call, events_of, planning, run_chat, summaries
from ledger_kit import make_ledger

from fact_extractor.chat.ctx import Proposal
from fact_extractor.chat.fastpath import answers_now, carried_ids, read_in_full
from fact_extractor.settings import Settings

COMPOSE = Settings(compose_effort="low")  # a compose step, no breakdown


def tool(result):
    return {"role": "tool", "tool_call_id": "c", "content": json.dumps(result)}


READ = [tool({"facts": [{"fact_id": "f_0000000001", "text": "Bids due March 3"}]}),
        tool({"results": [{"query": "q", "hits": [{"fact_id": "f_0000000002", "text": "Questions due March 1"},
                                                  {"fact_id": "f_0000000003", "sent_before": True}]}]})]
ONE = Proposal(steps=["Answer with the due dates [f_0000000001] [f_0000000002]"], findings="", answer_only=True)


def test_a_fact_counts_as_read_only_when_a_tool_returned_its_text():
    assert set(read_in_full(READ)) == {"f_0000000001", "f_0000000002"}  # the sent_before stub does not count


def test_every_check_must_hold_to_answer_at_once():
    assert answers_now(ONE, READ, composing=True)
    for wrong in (
        Proposal(steps=ONE.steps, answer_only=False),  # the planner did not say so
        Proposal(steps=[*ONE.steps, "Answer"], answer_only=True),  # more than one step
        Proposal(steps=ONE.steps, answer_only=True, changes=[object()]),  # it lists a change
        Proposal(steps=ONE.steps, answer_only=True, assumed="they meant the RFP"),  # it assumes something
        Proposal(steps=["Answer from [f_0000000003]"], answer_only=True),  # a fact never read in full
        Proposal(steps=["Answer"], findings="see [f_0000000009]", answer_only=True),  # named in the findings only
    ):
        assert not answers_now(wrong, READ, composing=True), wrong
    assert not answers_now(ONE, READ, composing=False)  # no compose step
    assert not answers_now(Proposal(steps=["Answer"], answer_only=True), [], composing=True)  # nothing was read


def test_a_fact_the_team_added_counts_in_the_fast_path_like_one_read_from_a_document():
    read = [tool({"facts": [{"fact_id": "u_00000000a1", "text": "Late questions are accepted"}]})]
    assert answers_now(Proposal(steps=["Answer from [u_00000000a1]"], answer_only=True), read, composing=True)
    assert not answers_now(Proposal(steps=["Answer from [u_00000000b2]"], answer_only=True), read, composing=True)  # never read in full
    assert carried_ids([*READ, *read], ["Settled by [u_00000000a1]"]) == ["u_00000000a1", "f_0000000001", "f_0000000002"]


def _plan(ids, **extra):
    return call("propose_plan", "p", steps=[f"Answer with the due date {' '.join(f'[{i}]' for i in ids)}"], changes=[],
                **extra)


async def test_a_one_step_plan_its_lookups_answer_is_written_by_compose_at_once(tmp_path):
    ledger = make_ledger(tmp_path)
    model = ScriptedChat([call("get_fact", "g", fact_id="f_d2")], [_plan(["f_d2"], answer_only=True)],
                         ["Bids are due March 5 [f_d2]."])
    events = await run_chat(ledger, summaries(), model, "When are bids due?", planning("never"), settings=COMPOSE)
    assert [c.effort for c in model.chat_calls] == [None, None, "low"]  # two planning calls, then compose: no loop call
    assert events[-1]["message"]["text"].endswith("Bids are due March 5 [f_d2].")
    plans = [e for e in events if e["type"] == "plan"]
    assert all(s["done"] for s in plans[-1]["steps"]) and "answered from the lookups" in plans[-1]["note"]


async def test_without_answer_only_or_when_compose_fails_the_plan_is_carried_out(tmp_path):
    ledger = make_ledger(tmp_path)
    model = ScriptedChat([call("get_fact", "g", fact_id="f_d2")], [_plan(["f_d2"])],
                         [call("update_plan", "u", done=[1])], ["Draft."], ["Bids are due March 5."])
    await run_chat(ledger, summaries(), model, "When are bids due?", planning("never"), settings=COMPOSE)
    assert len(model.chat_calls) == 4 and model.chat_calls[2].effort is None  # carried out: a loop call after planning
    # compose fails at once: the plan is carried out; its tick goes straight to compose again (no draft round)
    model = ScriptedChat([call("get_fact", "g", fact_id="f_d2")], [_plan(["f_d2"], answer_only=True)], RuntimeError("down"),
                         [call("update_plan", "u", done=[1])], ["Bids are due March 5."])
    events = await run_chat(make_ledger(tmp_path / "b"), summaries(), model, "When are bids due?", planning("never"), settings=COMPOSE)
    assert [c.effort for c in model.chat_calls] == [None, None, "low", None, "low"]
    assert events[-1]["message"]["text"].endswith("Bids are due March 5.")
    assert "carried out the plan" in [e for e in events if e["type"] == "plan"][-1]["note"]


async def test_after_the_last_step_is_ticked_compose_writes_the_reply_with_no_draft_round(tmp_path):
    ledger = make_ledger(tmp_path)
    model = ScriptedChat([call("get_fact", "g", fact_id="f_d2")], [_plan(["f_d2"])],
                         [call("get_fact", "h", fact_id="f_d2")], [call("update_plan", "u", done=[1])], ["Composed."])
    events = await run_chat(ledger, summaries(), model, "When are bids due?", planning("never"), settings=COMPOSE)
    assert [c.effort for c in model.chat_calls] == [None, None, None, None, "low"]  # no draft call between the tick and compose
    assert events[-1]["message"]["text"].endswith("Composed.")


async def test_every_call_logs_its_time_to_the_first_token(tmp_path):
    ledger = make_ledger(tmp_path)
    await run_chat(ledger, summaries(), ScriptedChat(["Hi."]), "hello")
    [c] = [e for e in events_of(ledger) if e["event"] == "llm_call"]
    assert c["first_token_seconds"] >= 0
