"""The turn as a state machine: one test for each transition of `turn.TRANSITIONS`, by the trace of stages a turn went through."""

import pytest
from chatkit import JSON_PLAN, NO_COMPOSE, ScriptedChat, call, planning, summaries
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import Agent
from fact_extractor.chat.fastpath import CARRY_MAX
from fact_extractor.chat.plan import ASKED, AWAITING, Route, Step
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


# --- the facts planning read are carried to the next message (DECISIONS 9.32) ----------------------------------------------

CRITERIA = [fact(f"f_x{n:02d}", "D", f"Criterion {n} counts {n} points", [cite(f"p{n}.1", 1, f"Criterion {n}.")]) for n in range(1, 46)]


def read_all(ids, per_call=15):
    """One round of lookups that read every fact of `ids` in full."""
    return [call("get_fact", f"g{i}", fact_ids=ids[i : i + per_call]) for i in range(0, len(ids), per_call)]


async def go(ledger, model, plan, text):
    turn = Turn(Agent(ledger, summaries(), model, plan, None, NO_COMPOSE), text)
    events = [e async for e in turn.events()]
    return turn, events


def system_texts(model, call_no=0):
    return [m["content"] for m in model.seen[call_no] if m["role"] == "system"]


def carried_in(text):
    """The rows of the carried facts a message holds, as (ID, text) pairs in order."""
    import json

    return [(r["fact_id"], r["text"]) for r in json.loads(text.rsplit("\n", 1)[1])]


async def plan_waiting_on_forty_five_facts(ledger):
    ids = [f["fact_id"] for f in CRITERIA]
    named = ["f_x44", "f_x45"]  # read last, named in the steps
    plan = call("propose_plan", "p", steps=["Chart [f_x44] and [f_x45]", "Answer"], findings="Both matter.", changes=[])
    return await go(ledger, ScriptedChat([*read_all(ids)], [plan]), planning("always"), "Chart the criteria"), named


async def test_a_yes_hands_the_run_step_the_facts_planning_read_named_ones_first_and_capped(tmp_path):
    ledger = make_ledger(tmp_path, CRITERIA)
    (first, _), named = await plan_waiting_on_forty_five_facts(ledger)
    assert first.s.route.status == AWAITING and len(first.s.route.read) == CARRY_MAX
    model = ScriptedChat(["Done."])
    second, _ = await go(ledger, model, planning("always", "approve"), "Yes, go ahead")
    execute = next(t for t in system_texts(model) if t.startswith("Carry out this plan"))
    assert "Facts you read while planning, as they stand now:" in execute
    ids = [i for i, _ in carried_in(execute)]
    assert ids == [*named, *(f"f_x{n:02d}" for n in range(1, CARRY_MAX - 1))]  # the named, then the order read, 40 in all
    assert {i for i, _ in carried_in(execute)} <= second.s.ctx.sent and set(ids) <= second.s.ctx.sent


async def test_a_fact_edited_between_the_two_turns_shows_its_new_text_and_a_deleted_one_is_left_out(tmp_path):
    ledger = make_ledger(tmp_path, CRITERIA)
    await go(ledger, ScriptedChat(read_all(["f_x01", "f_x02", "f_x03"]), [call("propose_plan", "p", steps=["Read [f_x01]", "Answer"], changes=[])]),
             planning("always"), "Read them")
    ledger.edit_fact("f_x01", {"text": "Criterion 1 counts 99 points"}, "corrected")
    ledger.delete("f_x02", "not a criterion")
    model = ScriptedChat(["Done."])
    await go(ledger, model, planning("always", "approve"), "Yes")
    execute = next(t for t in system_texts(model) if t.startswith("Carry out this plan"))
    assert carried_in(execute) == [("f_x01", "Criterion 1 counts 99 points"), ("f_x03", "Criterion 3 counts 3 points")]


async def test_a_plan_that_read_nothing_adds_no_facts_to_the_execute_message(tmp_path):
    ledger = make_ledger(tmp_path)
    await waiting_plan(ledger)
    model = ScriptedChat(["Done."])
    await go(ledger, model, planning("always", "approve"), "ok")
    execute = next(t for t in system_texts(model) if t.startswith("Carry out this plan"))
    assert "Facts you read" not in execute


def test_the_route_record_keeps_what_was_read_and_the_asked_status():
    route = Route("forced", steps=[Step("Chart [f_x01]")], question="Include F?", status=ASKED, read=["f_x01", "f_x02"])
    again = Route.from_record(route.record())
    assert (again.read, again.status, again.question) == (["f_x01", "f_x02"], ASKED, "Include F?")
    assert "read" not in Route("forced").record()


async def test_the_answer_to_the_chats_question_explores_in_full_with_the_facts_read_before_asking(tmp_path):
    ledger = make_ledger(tmp_path, CRITERIA)
    first, events = await go(ledger, ScriptedChat(read_all(["f_x05", "f_x06"]), [call("propose_plan", "p", question="Include F?")]),
                             planning("never"), "Chart the criteria")
    assert events[-1]["message"]["planning"]["status"] == ASKED and events[-1]["message"]["planning"]["read"] == ["f_x05", "f_x06"]
    model = ScriptedChat([JSON_PLAN], ["Done."])
    second, _ = await go(ledger, model, planning("never"), "Yes, include F")
    asked = [t for t in system_texts(model) if t.startswith("Your last reply asked the customer: Include F?")]
    assert len(asked) == 1 and "Their message answers it." in asked[0]
    assert carried_in(asked[0]) == [("f_x05", "Criterion 5 counts 5 points"), ("f_x06", "Criterion 6 counts 6 points")]
    assert second.s.ctx.sent == set()  # the winners step reads tool results, so nothing is marked as sent
    third = ScriptedChat([JSON_PLAN], ["Done."])
    await go(ledger, third, planning("never"), "And another thing")  # the answer was a plain one: nothing to carry
    assert not any("Your last reply asked" in t for t in system_texts(third))
