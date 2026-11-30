"""The turn as a state machine: one test for each transition of `turn.TRANSITIONS`, by the trace of stages a turn went through."""

import pytest
from chatkit import JSON_PLAN, NO_COMPOSE, ScriptedChat, call, make_ledger, planning, summaries

from fact_extractor.chat import Agent
from fact_extractor.chat.turn import TRANSITIONS, Stage, Turn

S = Stage
EDIT = call("edit_fact", "e1", fact_id="f_d2", text="Bids due March 6", values_removed=True, reason="r")
PROPOSE_ONE = call("propose_plan", "p1", steps=["Change [f_d2]", "Answer"], changes=[{"op": "edit", "id": "f_d2"}])


@pytest.fixture
def ledger(tmp_path):
    return make_ledger(tmp_path)


async def play(ledger, model, plan, text="hello"):
    turn = Turn(Agent(ledger, summaries(), model, plan, None, NO_COMPOSE), text)
    events = [e async for e in turn.events()]
    return turn.trace, events


async def waiting_plan(ledger, ask="always"):
    """A first turn that ends with a plan waiting for a yes; returns the planning to answer it with."""
    trace, _ = await play(ledger, ScriptedChat([JSON_PLAN]), planning(ask), "Check every deadline")
    return trace


def test_every_stage_has_its_exits_and_only_done_has_none():
    assert [s for s, to in TRANSITIONS.items() if not to] == [S.DONE]
    assert set(TRANSITIONS) == set(Stage)


async def test_start_to_run_without_planning_is_the_plain_loop(ledger):
    trace, _ = await play(ledger, ScriptedChat(["Hi."]), None)
    assert trace == [S.START, S.RUN, S.FINISH, S.DONE]


async def test_start_to_explore_to_ask_when_the_plan_waits(ledger):
    trace, events = await play(ledger, ScriptedChat([JSON_PLAN]), planning("always"))
    assert trace == [S.START, S.EXPLORE, S.ASK, S.FINISH, S.DONE] and events[-1]["message"]["planning"]["status"] == "awaiting_approval"


async def test_explore_to_ask_with_a_question(ledger):
    trace, events = await play(ledger, ScriptedChat([call("propose_plan", question="Which date?")]), planning("never"))
    assert trace == [S.START, S.EXPLORE, S.ASK, S.FINISH, S.DONE] and events[-1]["message"]["text"] == "Which date?"


async def test_explore_to_show_to_run_when_the_plan_need_not_wait(ledger):
    trace, _ = await play(ledger, ScriptedChat([JSON_PLAN], ["Done."]), planning("never"))
    assert trace == [S.START, S.EXPLORE, S.SHOW, S.RUN, S.FINISH, S.DONE]


async def test_explore_to_run_when_no_plan_could_be_written(ledger):
    trace, events = await play(ledger, ScriptedChat(["I will just do it."], ["Still no plan."], ["Answer."]), planning("never"))
    assert trace == [S.START, S.EXPLORE, S.RUN, S.FINISH, S.DONE] and "ran without a plan" in events[-1]["message"]["planning"]["note"]


async def test_start_to_judge_to_approve_to_run(ledger):
    await waiting_plan(ledger)
    trace, _ = await play(ledger, ScriptedChat([call("update_plan", done=[1, 2])], ["All match."]), planning("always", "approve"), "ok")
    assert trace == [S.START, S.JUDGE, S.APPROVE, S.RUN, S.FINISH, S.DONE]


async def test_judge_to_cancel(ledger):
    await waiting_plan(ledger)
    trace, events = await play(ledger, ScriptedChat(), planning("always", "cancel"), "no")
    assert trace == [S.START, S.JUDGE, S.CANCEL, S.FINISH, S.DONE] and events[-1]["message"]["planning"]["status"] == "cancelled"


async def test_judge_to_revise_to_ask(ledger):
    await waiting_plan(ledger)
    trace, _ = await play(ledger, ScriptedChat([JSON_PLAN]), planning("always", "revise"), "skip the check")
    assert trace == [S.START, S.JUDGE, S.REVISE, S.ASK, S.FINISH, S.DONE]


async def test_judge_to_explore_for_a_new_request(ledger):
    await waiting_plan(ledger)
    trace, events = await play(ledger, ScriptedChat([JSON_PLAN]), planning("always", "new_request"), "something else")
    assert trace == [S.START, S.JUDGE, S.EXPLORE, S.ASK, S.FINISH, S.DONE]
    assert events[-1]["message"]["planning"]["source"] == "forced"


async def test_run_to_wait_when_a_plan_proposed_again_needs_a_yes(ledger):
    first = call("propose_plan", "p1", steps=["Read [f_d2]", "Answer"], changes=[])
    again = call("propose_plan", "p2", steps=["Change [f_d2]", "Answer"], changes=[{"op": "edit", "id": "f_d2"}, {"op": "edit", "id": "f_d3"}])
    trace, events = await play(ledger, ScriptedChat([first], [again]), planning("risky"))
    assert trace == [S.START, S.EXPLORE, S.SHOW, S.RUN, S.WAIT, S.FINISH, S.DONE]
    assert events[-1]["message"]["planning"]["status"] == "awaiting_approval"


async def test_a_failure_goes_to_finish_and_the_stream_still_ends_with_done(ledger):
    trace, events = await play(ledger, ScriptedChat(RuntimeError("network down")), None)
    assert trace == [S.START, S.RUN, S.FINISH, S.DONE]
    assert [e["type"] for e in events] == ["error", "done"] and "network down" in events[0]["message"]


async def test_a_failure_while_planning_also_goes_to_finish(ledger):
    trace, events = await play(ledger, ScriptedChat(RuntimeError("boom")), planning("never"))
    assert trace == [S.START, S.EXPLORE, S.FINISH, S.DONE] and events[-1]["type"] == "done"


async def test_a_transition_that_is_not_in_the_table_is_refused(ledger):
    turn = Turn(Agent(ledger, summaries(), ScriptedChat(), None), "x")
    with pytest.raises(ValueError, match="cannot go from start to cancel"):
        turn.goto(S.CANCEL)
