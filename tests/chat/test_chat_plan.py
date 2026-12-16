"""The chat's plan mode: plans that list their changes, when they wait for a yes, and the feedback judge. No model is called."""

import json

import pytest
from chatkit import (
    JSON_PLAN, SHOWN, FakeDecisions, StubJudge, ScriptedChat, call, ctx_of, decisions_client, events_of, planning, run_chat, summaries,
    types,
    verdict,
)
from ledger_kit import make_ledger

from fact_extractor.chat import AWAITING, ChatStore, Judge, Planning
from fact_extractor.chat import plan as P
from fact_extractor.chat import planprompts as PP
from fact_extractor.chat.explore import EXPLORE_ROUNDS
from fact_extractor.chat.guards import is_record, made_ids, open_conflict, unmade
from fact_extractor.chat.plan import VERDICTS, Change, Step
from fact_extractor.chat.prompt import COMPOSE_INSTRUCTION, COMPOSE_SHAPE_CHANGE, COMPOSE_SHAPE_CHECK
from fact_extractor.chat.rounds import PLAN_ROUNDS
from fact_extractor.chat.tools import PLAN_TOOL_SPECS, TOOL_SPECS
from fact_extractor.llm import ModelUnavailable, OpenAIDecisionsClient
from fact_extractor.settings import Settings


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


async def run(ws, svc, model, plan, text="hello"):
    return [e async for e in __import__("chatkit").chat(__import__("chatkit").Agent(ws, svc, model, plan, None, __import__("chatkit").NO_COMPOSE), text)]


Tools = ScriptedChat  # records the tool names offered on each call as `.tools`


# --- the Decisions judge ------------------------------------------------------------------


async def test_the_judge_without_a_key_raises_model_unavailable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ModelUnavailable):
        await Judge(OpenAIDecisionsClient("gpt-6-luna")).judge("c", "Plan: 1) x", "yes")


async def test_judge_needs_a_confident_answer_to_approve():
    fake = FakeDecisions(verdict("approve"), verdict("approve", 0.5), RuntimeError("down"), verdict("cancel"))
    judge = Judge(decisions_client(fake))
    assert (await judge.judge("c", "Plan: 1) x", "yes")).verdict == "approve"
    unsure = await judge.judge("c", "Plan: 1) x", "hmm")
    assert (unsure.verdict, unsure.source) == ("revise", "fallback")
    assert (await judge.judge("c", "Plan: 1) x", "yes")).verdict == "revise"  # a failure never approves
    assert (await judge.judge("c", "Plan: 1) x", "stop")).verdict == "cancel"
    req = fake.requests[0]
    assert set(req["questions"]["q"].choices) == set(VERDICTS)
    assert [m.content for m in req["input"]][1:] == ["PLAN\nPlan: 1) x", "CUSTOMER REPLY\nyes"]


def test_planning_from_the_settings():
    from fact_extractor.chat.judge import planning_from

    default = planning_from(Settings.from_mapping({}))
    assert default.ask == "risky" and isinstance(default.judge, Judge)
    for value in ("never", "always", "RISKY"):
        assert planning_from(Settings.from_mapping({"FACT_EXTRACTOR_CHAT_PLAN_APPROVAL": value})).ask == value.lower()
    for gone in ("on", "heavy", "off", "sometimes"):  # the values of the older modes are gone
        with pytest.raises(ValueError, match="risky, always, never"):
            Settings.from_mapping({"FACT_EXTRACTOR_CHAT_PLAN_APPROVAL": gone})
    assert Settings.from_mapping({"FACT_EXTRACTOR_CHAT_PLANNING": "plan"}).planning_approval == "risky"  # the one value that still means what it says
    for gone in ("auto", "direct", "light", "heavy", "off"):  # a mode that is gone is refused, not run as another
        with pytest.raises(ValueError, match="that mode is gone"):
            Settings.from_mapping({"FACT_EXTRACTOR_CHAT_PLANNING": gone})


# --- the plan helpers ----------------------------------------------------------------------------------


def test_parse_plan_reads_json_or_numbered_lines():
    assert P.parse_plan('Sure. {"steps": ["find deadlines", " ", "answer"]}') == ["find deadlines", "answer"]
    assert P.parse_plan("1. search\n2) edit\n- answer\nnot a step") == ["search", "edit", "answer"]
    assert P.parse_plan("no plan here") == []
    assert len(P.parse_plan(json.dumps({"steps": [f"s{i}" for i in range(30)]}))) == PP.MAX_STEPS


def test_update_steps_marks_done_and_revises_the_rest():
    steps = [Step(s) for s in ("a", "b", "c")]
    P.update_steps(steps, [1], ["x", "y"])
    assert steps == [Step("a", True), Step("x"), Step("y")]
    with pytest.raises(ValueError):
        P.update_steps(steps, [9], None)
    with pytest.raises(ValueError):
        P.update_steps(steps, None, ["", "z"])


# --- the plan loop, carried out at once ------------------------------------------------------------------------------


async def test_no_planning_is_the_old_loop_and_stores_no_planning(ws, svc):
    events = await run(ws, svc, ScriptedChat(["Hi."]), None)
    assert types(events) == ["text", "done"] and "planning" not in events[-1]["message"]


async def test_a_plan_is_shown_then_executed_with_update_plan(ws, svc):
    model = Tools(
        [JSON_PLAN],  # planning: answered with the plan straight away, no lookups
        [call("search", query="deadline"), call("update_plan", "call_2", done=[1])],
        [call("update_plan", "call_3", done=[2], revise=["Answer with the one mismatch"])],
        ["One deadline does not match [f_d3]."],
    )
    events = await run(ws, svc, model, planning("never"), "Check every deadline")
    assert model.tools[0] == model.tools[1] and "propose_plan" in model.tools[0] and "update_plan" in model.tools[1]
    assert "update_plan" not in [t["function"]["name"] for t in TOOL_SPECS]
    assert "propose_plan" not in [t["function"]["name"] for t in TOOL_SPECS]
    assert "Call propose_plan" in model.seen[0][-1]["content"]
    assert model.seen[1][-2] == {"role": "assistant", "content": SHOWN}
    assert model.seen[1][-1]["role"] == "system" and "1. Find the deadlines" in model.seen[1][-1]["content"]
    assert model.seen[1][-1]["content"].startswith(PP.PLANNING_OVER)
    assert events[0] == {"type": "text", "delta": SHOWN + "\n\n"}
    assert sum(1 for e in events if e["type"] == "plan") == 3  # the start, then after each update_plan
    final = events[-1]["message"]
    assert final["planning"]["steps"] == [
        {"step": "Find the deadlines", "done": True},
        {"step": "Check each against the schedule", "done": True},
        {"step": "Answer with the one mismatch", "done": False},
    ]
    assert final["text"].endswith("One deadline does not match [f_d3].")
    assert "status" not in final["planning"]


async def test_plan_cannot_be_reworded_before_any_tool_result(ws, svc):
    plan = planning("always")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    model = Tools(
        [call("update_plan", revise=["Shorter step one", "Answer"])],  # rewording straight away: refused
        [call("search", "call_2", query="deadline"), call("update_plan", "call_3", done=[1])],
        [call("update_plan", "call_4", revise=["Answer"])],  # after a lookup: allowed
        ["Done."],
    )
    events = await run(ws, svc, model, plan, "go ahead")
    plan_tools = [e for e in events if e["type"] == "tool" and e["name"] == "update_plan"]
    assert [e["ok"] for e in plan_tools] == [False, True, True]
    assert "revise only after" in plan_tools[0]["label"]
    final = events[-1]["message"]["planning"]["steps"]
    assert final == [{"step": "Find the deadlines", "done": True}, {"step": "Answer", "done": False}]
    assert "never to reword" in model.seen[0][-1]["content"]


async def test_plan_can_be_reworded_after_a_tool_that_failed(ws, svc):
    plan = planning("always")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    model = Tools(
        [call("get_fact", fact_id="f_missing"), call("update_plan", "call_2", done=[1], revise=["Answer"])],  # the failed lookup shows a step is wrong
        ["Done."],
    )
    events = await run(ws, svc, model, plan, "go ahead")
    tools = [e for e in events if e["type"] == "tool"]
    assert [(e["name"], e["ok"]) for e in tools] == [("get_fact", False), ("update_plan", True)]
    assert events[-1]["message"]["planning"]["steps"][-1] == {"step": "Answer", "done": False}


async def test_revise_equal_to_the_steps_left_is_no_revision_even_before_a_tool_result(ws, svc):
    plan = planning("always")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    model = Tools([call("update_plan", done=[1], revise=["Check each against the schedule", "Answer"])],
                  [call("update_plan", "call_2", revise=["Check each against the schedule", "Answer with the one mismatch"])], ["Done."])
    events = await run(ws, svc, model, plan, "go ahead")
    plan_tools = [e for e in events if e["type"] == "tool" and e["name"] == "update_plan"]
    assert [e["ok"] for e in plan_tools] == [True, False]  # the same steps pass; a reworded last step is still refused
    assert "revise only after" in plan_tools[1]["label"]
    steps = events[-1]["message"]["planning"]["steps"]
    assert steps[0] == {"step": "Find the deadlines", "done": True} and len(steps) == 3


def test_an_empty_revise_keeps_the_steps_left():
    steps = [Step("a"), Step("b"), Step("c")]
    assert P.update_steps(steps, [1], []) == [Step("a", True), Step("b"), Step("c")]


async def test_a_plan_that_cannot_be_written_runs_as_the_plain_loop(ws, svc):
    model = ScriptedChat(["I will just do it."], ["Still no plan."], ["Answer."])
    events = await run(ws, svc, model, planning("never"))
    final = events[-1]["message"]
    assert final["text"] == "Answer." and "ran without a plan" in final["planning"]["note"] and "steps" not in final["planning"]
    assert "JSON only" in model.seen[1][-1]["content"]  # one more call, no tools, that must write the plan
    assert model.seen[2][-1]["role"] == "user"  # then the plain tool loop: no plan to carry out


async def test_a_plan_gets_more_rounds(ws, svc):
    loop = [[call("search", f"c{i}", query="x")] for i in range(PLAN_ROUNDS)]
    events = await run(ws, svc, ScriptedChat(['{"steps": ["search", "answer"]}'], *loop, ["Done."]), planning("never"))
    assert sum(1 for e in events if e["type"] == "tool") == PLAN_ROUNDS
    assert f"after {PLAN_ROUNDS} rounds" in events[-2]["message"]


async def test_update_plan_without_a_plan_is_an_error_for_the_model(ws, svc):
    events = await run(ws, svc, ScriptedChat([call("update_plan", done=[1])], ["ok"]), None)
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is False and "no plan" in tool["label"]


# --- a plan that waits -------------------------------------------------------------------------------------------


async def test_an_approved_plan_runs_its_stored_steps(ws, svc):
    plan = planning("always")
    first = await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    assert first[-1]["message"]["text"] == f"{SHOWN}\n\n{PP.ASK_APPROVAL}"
    model = Tools([call("update_plan", done=[1, 2])], ["All match."])
    events = await run(ws, svc, model, plan, "ok")
    assert "update_plan" in model.tools[0]  # no new planning call: the stored plan runs
    assert "1. Find the deadlines" in model.seen[0][-1]["content"]
    final = events[-1]["message"]
    assert [s["done"] for s in final["planning"]["steps"]] == [True, True, False]
    assert final["planning"]["status"] == "approved" and final["text"] == "All match."


async def test_revise_writes_the_plan_again_and_asks_again(ws, svc):
    plan = planning("always", "revise")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    model = Tools(['{"steps": ["Find the deadlines", "Answer"]}'])
    events = await run(ws, svc, model, plan, "skip the schedule check")
    assert len(model.tools) == 1  # one planning call, nothing carried out
    assert [m["content"] for m in model.seen[0][-2:]][0] == PP.REVISE_PROMPT
    assert "Call propose_plan" in model.seen[0][-1]["content"]
    final = events[-1]["message"]
    assert final["text"] == f"Plan:\n1. Find the deadlines\n2. Answer\n\n{PP.ASK_APPROVAL}"
    assert final["planning"]["status"] == AWAITING and final["planning"]["feedback"]["verdict"] == "revise"


async def test_cancel_makes_no_model_call(ws, svc):
    plan = planning("always", "cancel")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Remove the risks")
    model = ScriptedChat()
    events = await run(ws, svc, model, plan, "no, leave it")
    assert model.seen == []
    final = events[-1]["message"]
    assert final["text"] == PP.CANCELLED and final["planning"]["status"] == "cancelled"
    assert P.pending_plan(ChatStore(ws.bid).messages()) is None


async def test_new_request_forgets_the_plan_and_gets_a_plan_of_its_own(ws, svc):
    plan = planning("always", "new_request")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Do a and b")
    events = await run(ws, svc, ScriptedChat(["Let me see."], ["No plan."], ["The deadline is March 3."]), plan, "when is it due?")
    final = events[-1]["message"]
    assert final["text"] == "The deadline is March 3."
    assert final["planning"]["source"] == "forced" and final["planning"]["feedback"]["verdict"] == "new_request"


async def test_only_the_last_message_can_hold_a_waiting_plan():
    asking = {"role": "assistant", "planning": {"status": AWAITING, "steps": [{"step": "x", "done": False}]}}
    assert P.pending_plan([asking]).steps == [Step("x")]
    assert P.pending_plan([asking, {"role": "user"}]) is None
    assert P.pending_plan([{"role": "assistant", "planning": {"status": "approved"}}]) is None
    assert P.pending_plan([]) is None


async def test_a_stored_plan_without_changes_lists_none():
    asking = {"role": "assistant", "planning": {"status": AWAITING, "steps": [{"step": "x", "done": False}]}}
    pending = P.pending_plan([asking])
    assert pending.changes == [] and P.change_ids(pending.changes) == set()
    assert pending.record()["changes"] == []


# --- the judge in the chat --------------------------------------------------------------------------------


async def test_the_judge_sees_recent_conversation_and_state(ws, svc):
    fake = FakeDecisions(verdict("revise"))
    plan = Planning(Judge(decisions_client(fake)), "always")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "first")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "second")
    context = fake.requests[0]["input"][0].content
    assert "USER: first" in context and "ASSISTANT: Plan:" in context and "facts" in context
    assert fake.requests[0]["input"][1].content.startswith("PLAN\nPlan:")
    assert fake.requests[0]["input"][2].content == "CUSTOMER REPLY\nsecond"


async def test_planning_call_keeps_the_plan_tool_list_but_refuses_tools(ws, svc):
    model = ScriptedChat(["Let me think."], [JSON_PLAN], ["Done."])
    await run(ws, svc, model, planning("never"))
    explore, plan, loop = model.chat_calls
    names = [[t["function"]["name"] for t in c.tools] for c in (explore, plan, loop)]
    assert names[0] == names[1] == names[2] and "update_plan" in names[1]  # one prefix for every call
    assert (explore.allow_tools, plan.allow_tools, loop.allow_tools) == (True, False, True)


# --- looking things up before the plan ---------------------------------------------------------


EXPLORED = [call("search", "x1", query="deadline"),
            call("get_fact", "x2", fact_id="f_d1")]
PROPOSE = call("propose_plan", "x4", steps=["Check [f_d1] against the schedule", "Answer"], changes=[],
               findings="[f_d1] says bids are due March 3; the schedule lists March 5.")


async def test_a_plan_looks_things_up_and_refuses_changes_before_proposing(ws, svc):
    model = Tools(EXPLORED, [call("edit_fact", "x3", fact_id="f_d1", text="Bids due March 5", reason="r")], [PROPOSE])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [(e["name"], e["ok"]) for e in tools] == [("search", True), ("get_fact", True), ("edit_fact", False),
                                                     ("propose_plan", True)]
    assert "while you plan" in tools[2]["label"] and ws.state().get("f_d1")["text"] == "Bids due March 3"
    assert not [e for e in events if e["type"] == "changed"]
    final = events[-1]["message"]
    assert final["text"] == f"Plan:\n1. Check [f_d1] against the schedule\n2. Answer\n\n{PP.ASK_APPROVAL}"
    assert final["planning"]["status"] == AWAITING and "March 5" in final["planning"]["findings"]
    assert [t["name"] for t in final["tools"]] == ["search", "get_fact", "edit_fact", "propose_plan"]
    # each lookup result is in view of the next planning call
    assert [m["tool_call_id"] for m in model.seen[2] if m["role"] == "tool"] == ["x1", "x2", "x3"]

    model = Tools([call("update_plan", done=[1])], ["They differ."])
    events = await run(ws, svc, model, planning("always"), "ok")
    execute = model.seen[0][-1]["content"]
    assert "1. Check [f_d1] against the schedule" in execute
    assert "What you found while planning:\n[f_d1] says bids are due March 3" in execute
    assert events[-1]["message"]["planning"]["findings"] == final["planning"]["findings"]


async def test_a_plan_in_one_turn_keeps_the_lookups_in_view(ws, svc):
    model = Tools(EXPLORED, [PROPOSE], [call("update_plan", done=[1])], ["They differ."])
    events = await run(ws, svc, model, planning("never"), "Check every deadline")
    run_call = model.seen[2]
    assert [m["tool_call_id"] for m in run_call if m["role"] == "tool"] == ["x1", "x2", "x4"]
    assert run_call[-1]["content"].startswith(PP.PLANNING_OVER)
    assert "What you found" not in run_call[-1]["content"]  # the lookups themselves are in view
    final = events[-1]["message"]
    assert final["text"].startswith("Plan:\n1. Check [f_d1]") and final["text"].endswith("They differ.")
    assert [s["done"] for s in final["planning"]["steps"]] == [True, False]


async def test_plan_lookups_are_capped_then_only_propose_plan_runs(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(EXPLORE_ROUNDS)]
    model = Tools(*lookups, [call("search", "s9", query="y"), PROPOSE])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True] * EXPLORE_ROUNDS + [False, True]
    assert "No more lookups" in tools[-2]["label"]
    assert model.seen[-1][-1] == {"role": "system", "content": PP.LAST_ROUND}
    assert events[-1]["message"]["planning"]["steps"][0]["step"] == "Check [f_d1] against the schedule"


async def test_a_plan_without_propose_is_written_as_json_with_findings(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(EXPLORE_ROUNDS + 1)]
    plan = '{"steps": ["Check [f_d1]", "Answer"], "findings": "[f_d1] is the only deadline."}'
    model = Tools(*lookups, [plan])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    assert sum(1 for e in events if e["type"] == "tool") == EXPLORE_ROUNDS + 1
    assert "JSON only" in model.seen[-1][-1]["content"] and "findings" in model.seen[-1][-1]["content"]
    final = events[-1]["message"]["planning"]
    assert [s["step"] for s in final["steps"]] == ["Check [f_d1]", "Answer"]
    assert final["findings"] == "[f_d1] is the only deadline."


async def test_propose_plan_is_an_error_once_the_plan_has_been_proposed_again_twice(ws, svc):
    def propose(n):
        return call("propose_plan", f"p{n}", steps=["Read [f_d1]", "Answer"], changes=[])

    model = Tools([propose(1)], [propose(2)], [propose(3)], [propose(4)], ["Done."])
    events = await run(ws, svc, model, planning("never"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True, True, True, False]
    assert "update_plan" in tools[-1]["label"]


async def test_decisions_calls_keep_the_whole_response_and_every_label_probability():
    fb = await Judge(decisions_client(FakeDecisions(verdict("approve")))).judge("c", "plan", "yes")
    assert set(fb.record()["probabilities"]) == set(VERDICTS)
    assert fb.call["response"]["model"] == "gpt-6-luna"
    assert fb.call["response"]["answers"]["q"]["confidence"] == 0.9


async def test_planning_can_end_with_a_question_instead_of_a_plan(ws, svc):
    ask = call("propose_plan", "q1", question="Which limit do you mean: the general liability per occurrence or the auto liability?")
    model = Tools([call("search", "s1", query="liability")], [ask])
    events = await run(ws, svc, model, planning("always"), "The liability limit should be $2M")
    final = events[-1]["message"]
    assert final["text"].startswith("Which limit do you mean")
    assert final["planning"]["question"].startswith("Which limit") and final["planning"]["status"] == "asked"
    assert "asked the customer" in final["planning"]["note"] and not final["planning"].get("steps")
    assert P.pending_plan(ChatStore(ws.bid).messages()) is None  # the answer is routed like any new message, not judged as approval

    model = Tools([JSON_PLAN])  # the customer's answer gets a plan of its own
    events = await run(ws, svc, model, planning("always"), "the per occurrence one")
    assert events[-1]["message"]["planning"]["status"] == AWAITING


async def test_planning_question_in_one_turn_runs_nothing(ws, svc):
    model = Tools([call("propose_plan", question="Which deadline do you mean?")])
    events = await run(ws, svc, model, planning("never"), "Move the deadline")
    assert len(model.seen) == 1 and events[-1]["message"]["text"] == "Which deadline do you mean?"


async def test_json_plan_fallback_can_ask_a_question(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(EXPLORE_ROUNDS + 1)]
    model = Tools(*lookups, ['{"question": "Which of the two dates?"}'])
    events = await run(ws, svc, model, planning("always"), "Fix the date")
    assert events[-1]["message"]["text"] == "Which of the two dates?"


def test_step_id_problems():
    known = {"f_d1", "f_d2", "f_d3", "f_d4", "f_d5"}
    assert P.step_id_problems(["Check [f_d1] and [f_d2]", "Answer"], known) == []
    assert "f_zz9, which no tool returned" in P.step_id_problems(["Check [f_zz9]"], known)[0]
    assert "[f_d1, f_d2]" in P.step_id_problems(["Check [f_d1, f_d2]"], known)[0]
    # a conflict is named by its own ID; written as a fact ID, the error says which conflict was meant
    conflicts = {"d:4b8290d677", "q:f_5f0f8cda8e"}
    assert P.step_id_problems(["Check [d:4b8290d677] and [q:f_5f0f8cda8e] with [f_d1]"], known, conflicts) == []
    assert P.step_id_problems(["Check [q:f_d1]"], known) == []  # the conflict of a Q fact the tools returned
    assert "conflict d:zz, which no tool returned" in P.step_id_problems(["Check [d:zz]"], known, conflicts)[0]
    assert P.step_id_problems(["Check [f_4b8290d677]"], known, conflicts) == [
        "step 1 names f_4b8290d677 is not a fact, it is conflict d:4b8290d677: write a conflict as the tools gave it, like [d:4b8290d677]"]
    assert "it is conflict q:f_5f0f8cda8e" in P.step_id_problems(["Check [f_f5f0f8cda8e]"], known, conflicts)[0]
    many = P.step_id_problems(["Read " + " ".join(f"[{i}]" for i in sorted(known))], known)
    assert many == [f"step 1 names 5 facts; name at most {PP.MAX_STEP_IDS} and put the rest in findings"]


def test_a_fact_the_team_added_is_a_fact_id_in_a_step():
    known = {"f_d1", "u_0123456789"}
    assert P.step_id_problems(["Check [f_d1] and [u_0123456789]"], known) == []
    assert "u_zz9, which no tool returned" in P.step_id_problems(["Check [u_zz9]"], known)[0]
    assert "[f_d1, u_0123456789]" in P.step_id_problems(["Check [f_d1, u_0123456789]"], known)[0]
    last = f"u_000000000{PP.MAX_STEP_IDS}"
    steps, moved = P.trim_step_ids(["Read " + " ".join(f"[u_000000000{i}]" for i in range(PP.MAX_STEP_IDS + 1))])
    assert moved == [last] and last not in steps[0]  # counted like any other fact, and the extra one handed back


def test_a_step_naming_too_many_facts_keeps_the_first_ones_and_hands_back_the_rest():
    steps, moved = P.trim_step_ids([
        "Explain it from [f_a1] and its controls [f_a2], [f_a3], [f_a4], [f_a5] and [f_a6].",
        "Answer with [f_a1]",
    ])
    assert steps == ["Explain it from [f_a1] and its controls [f_a2], [f_a3], [f_a4].", "Answer with [f_a1]"]
    assert moved == ["f_a5", "f_a6"]
    assert P.trim_step_ids(["Check [f_a1] and [f_a2]"]) == (["Check [f_a1] and [f_a2]"], [])
    assert P.step_id_problems(steps, {"f_a1", "f_a2", "f_a3", "f_a4"}) == []


async def test_a_plan_with_a_step_naming_five_facts_is_taken_at_once(ws, svc):
    five = call("propose_plan", "p1", steps=["Read [f_b1], [f_d1], [f_d2], [f_r1] and [f_s1]", "Answer"], changes=[],
                findings="The bid's basics.")
    events = await run(ws, svc, Tools([five]), planning("always"), "Sum up the bid")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True]  # no failed step, no second round
    planning_ = events[-1]["message"]["planning"]
    assert planning_["steps"][0]["step"] == "Read [f_b1], [f_d1], [f_d2], [f_r1]"
    assert "Also relevant: [f_s1]" in json.dumps(events)  # the fact taken out is kept in the findings


async def test_propose_plan_with_bad_ids_goes_back_to_the_model(ws, svc):
    bad = call("propose_plan", "p1", steps=["Check [f_nope] and [f_d1, f_d2]", "Answer"], changes=[])
    model = Tools([bad], [PROPOSE])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, True]
    assert "f_nope, which no tool returned" in tools[0]["label"]
    assert events[-1]["message"]["planning"]["steps"][0]["step"] == "Check [f_d1] against the schedule"


def records_ws(tmp_path):
    """A bid with one RFP fact, one fact from our notes, one from a call and one the chat has no document for (`f_open`: the buyer's
    text and the records wait for a yes, this one does not), all stating the same date."""
    from test_chat_loop import bid_fact

    facts = [bid_fact("f_rfp", 1, 1, "Proposals are due June 10", 1, "Schedule", cat="D"),
             bid_fact("f_open", 2, 1, "Proposals are due June 10", 1, "Schedule", cat="D"),
             bid_fact("f_note", 3, 1, "We plan to submit by June 10", 1, "Plan", cat="D"),
             bid_fact("f_call", 4, 1, "The buyer said proposals are due June 10", 1, "Call", cat="D", side="buyer")]
    return make_ledger(tmp_path, facts, documents=[
        {"no": 1, "playbook": "rfp", "file_name": "rfp.pdf"}, {"no": 3, "playbook": "deal-notes", "file_name": "n.md"},
        {"no": 4, "playbook": "call-transcript", "file_name": "call.json"}])


def svc_of():
    return summaries()


def test_facts_from_calls_and_our_notes_are_records(tmp_path):
    rws = records_ws(tmp_path)
    assert [is_record(ctx_of(rws, svc_of()), rws.state().get(i)) for i in ("f_rfp", "f_note", "f_call")] == [False, True, True]


# --- asking decided from what the plan changes ---------------------------------------------


def listed(ask, verdict="approve"):
    return planning(ask, verdict)


def edit(cid, fid):
    return call("edit_fact", cid, fact_id=fid, text=f"due June 17 ({fid})", values_removed=True, reason="r")


def test_resolving_the_conflict_the_card_named_is_named_by_the_customer():
    """DECISIONS 7.40 (2026-12-15): a conflict card's click is about that conflict; resolving it alone does not wait."""
    own, other = Change("resolve", "k_1"), Change("resolve", "k_2")
    why = lambda changes, **kw: P.why_ask("risky", changes, "", kind="do", conflict="k_1", **kw)  # noqa: E731
    assert why([own]) == ""
    assert why([own, Change("edit", "f_rfp")]) == ""  # the fact the answer names, with the resolve
    assert why([other]) == "it resolves a conflict" and why([own, other]) == "it resolves a conflict"
    assert why([own, Change("edit", "f_b", buyer=True)]) == "it changes the buyer's own text"
    assert why([own, Change("edit", "f_n", True), Change("edit", "f_m", True)]) == "it changes a record of what someone said"
    assert P.why_ask("risky", [own], "", kind="do", conflict="") == "it resolves a conflict"  # no card: as ever
    assert P.why_ask("risky", [own], "a guess", kind="do", conflict="k_1") == "it rests on a guess about what was meant"
    assert P.why_ask("always", [own], conflict="k_1") == "every plan waits"


def test_risky_asks_for_records_several_facts_and_conflicts():
    rfp, note = Change("edit", "f_rfp"), Change("edit", "f_note", True)
    assert P.why_ask("risky", []) == "" and P.why_ask("risky", [rfp]) == "" and P.why_ask("never", [rfp, note]) == ""
    assert P.why_ask("risky", [note]) == "it changes a record of what someone said"
    assert P.why_ask("risky", [rfp, Change("delete", "f_x")]) == "it changes 2 facts"
    assert P.why_ask("risky", [Change("resolve", "k_1")]) == "it resolves a conflict"
    assert P.why_ask("always", []) == "every plan waits"
    with pytest.raises(ValueError, match="unknown ask setting"):
        Planning(StubJudge("approve"), "sometimes")


async def test_a_record_may_be_edited_in_a_turn_with_no_plan_only_a_running_plan_restricts_records(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([call("edit_fact", fact_id="f_call", text="The buyer said June 17", values_removed=True, reason="r")], ["ok"])
    events = await run(rws, svc, model, None, "Fix the call fact [f_call] to June 17")
    assert next(e for e in events if e["type"] == "tool")["ok"] is True
    assert rws.state().get("f_call")["text"] == "The buyer said June 17"


async def test_a_listed_plan_runs_at_once_and_only_its_listed_changes_run(tmp_path, svc):
    rws = records_ws(tmp_path)
    propose = call("propose_plan", "p1", steps=["Change the due date in [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}])
    model = Tools([propose], [edit("e1", "f_open"), edit("e2", "f_note")], ["Done."])
    events = await run(rws, svc, model, listed("risky"), "The RFP due date is June 17")
    assert "In changes, list every fact" in model.seen[0][-1]["content"] and "changes" in str(PLAN_TOOL_SPECS[-1])
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, True, False]
    refused = [e for e in events if e["type"] == "tool" and not e["ok"]][0]
    assert "[f_note] is not in the changes the plan lists" in refused["label"]
    record = events[-1]["message"]["planning"]
    assert record["changes"] == [{"op": "edit", "id": "f_open"}] and "status" not in record and "ask_reason" not in record
    assert rws.state().get("f_open")["text"] == "due June 17 (f_open)" and "June 17" not in rws.state().get("f_note")["text"]


async def test_a_plan_that_changes_nothing_never_waits_under_risky(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([call("propose_plan", "p1", steps=["Read [f_open]", "Answer"], changes=[])], ["It is June 10."])
    events = await run(rws, svc, model, listed("risky"), "When is it due?")
    final = events[-1]["message"]
    assert final["text"].endswith("It is June 10.") and final["planning"]["changes"] == [] and "status" not in final["planning"]
    again = tmp_path / "again"
    again.mkdir()
    waits = await run(records_ws(again), svc, Tools([call("propose_plan", "p1", steps=["Read [f_open]", "Answer"], changes=[])]),
                      listed("always"), "When is it due?")
    assert waits[-1]["message"]["planning"]["status"] == AWAITING


async def test_a_plan_that_changes_a_record_waits_then_runs_what_it_listed(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = listed("risky")
    propose = call("propose_plan", "p1", steps=["Change [f_open]", "Change our note [f_note]", "Answer"],
                   changes=[{"op": "edit", "id": "f_open"}, {"op": "edit", "id": "f_note"}])
    first = await run(rws, svc, Tools([propose]), plan, "Proposals are now due June 17, update our note too")
    record = first[-1]["message"]["planning"]
    assert record["status"] == AWAITING and first[-1]["message"]["text"].endswith(PP.ASK_APPROVAL)
    assert record["ask_reason"] == "it changes a record of what someone said; it changes 2 facts"
    assert record["changes"][1] == {"op": "edit", "id": "f_note", "record": True}
    assert "June 17" not in rws.state().get("f_open")["text"]  # nothing ran
    events = await run(rws, svc, Tools([edit("e1", "f_open"), edit("e2", "f_note"), edit("e3", "f_call")], ["Done."]), plan, "yes")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, True, False]
    assert rws.state().get("f_note")["text"] == "due June 17 (f_note)"
    other = tmp_path / "never"
    other.mkdir()
    never = records_ws(other)
    model = Tools([propose], [edit("e2", "f_note")], ["Done."])
    events = await run(never, svc, model, listed("never"), "Proposals are now due June 17, update our note too")
    assert events[-1]["message"]["planning"].get("status") is None and never.state().get("f_note")["text"] == "due June 17 (f_note)"


async def test_a_listed_plan_must_give_real_ids(tmp_path, svc):
    rws = records_ws(tmp_path)
    steps = ["Change [f_open]", "Answer"]
    model = Tools([call("propose_plan", "p2", steps=steps, changes=[{"op": "edit", "id": "f_nope"}])],
                  [call("propose_plan", "p3", steps=steps, changes=[{"op": "edit", "id": "f_open"}])], ["Done."])
    events = await run(rws, svc, model, listed("never"), "Fix the RFP date")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, True]
    assert "no fact f_nope" in tools[0]["label"]


async def test_a_plan_without_changes_lists_none_and_a_change_it_missed_is_refused_then_waits_for_a_yes(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = listed("risky")
    steps = ["Read [f_open]", "Change our note [f_note]", "Answer"]
    model = Tools([call("propose_plan", "p1", steps=steps)],  # no changes given: an empty list, accepted
                  [edit("e1", "f_note")],  # not listed: refused when tried
                  [call("propose_plan", "p2", steps=steps, changes=[{"op": "edit", "id": "f_note"}])])  # a record: waits
    first = await run(rws, svc, model, plan, "Update our note to June 17")
    tools = [e for e in first if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True, False, True]
    assert "[f_note] is not in the changes the plan lists" in tools[1]["label"]
    record = first[-1]["message"]["planning"]
    assert record["status"] == AWAITING and record["changes"] == [{"op": "edit", "id": "f_note", "record": True}]
    assert "June 17" not in rws.state().get("f_note")["text"]  # nothing ran without its yes
    events = await run(rws, svc, Tools([edit("e2", "f_note"), edit("e3", "f_open")], ["Done."]), plan, "yes")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, False]
    assert rws.state().get("f_note")["text"] == "due June 17 (f_note)" and "June 17" not in rws.state().get("f_open")["text"]
    other = tmp_path / "again"
    other.mkdir()
    never = records_ws(other)  # a plan that waits under "always" before any change is tried
    waits = await run(never, svc, Tools([call("propose_plan", "p1", steps=steps)]), listed("always"), "Update our note to June 17")
    assert waits[-1]["message"]["planning"]["status"] == AWAITING and waits[-1]["message"]["planning"]["changes"] == []


async def test_a_change_written_with_fact_id_or_conflict_id_is_accepted(tmp_path, svc):
    rws = records_ws(tmp_path)
    steps = ["Change [f_open]", "Answer"]
    model = Tools([call("propose_plan", "p1", steps=steps, changes=[{"op": "edit", "fact_id": "f_open"}])], ["Done."])
    events = await run(rws, svc, model, listed("never"), "Fix the RFP date")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True]
    assert events[-1]["message"]["planning"]["changes"] == [{"op": "edit", "id": "f_open"}]


async def test_a_resolve_written_with_conflict_id_is_accepted(ws, svc):
    cid = open_conflict(ctx_of(ws, svc), "f_d1")["id"]
    model = Tools([call("propose_plan", "p1", steps=["Resolve [f_d1]", "Answer"], changes=[{"op": "resolve", "conflict_id": cid}])], ["Done."])
    events = await run(ws, svc, model, listed("never"), "Resolve the deadline conflict")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True]
    assert events[-1]["message"]["planning"]["changes"] == [{"op": "resolve", "id": cid}]


async def test_a_plan_written_as_text_keeps_the_changes_that_are_right(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = '{"steps": ["Change [f_open]", "Answer"], "changes": [{"op": "edit", "id": "f_open"}, {"op": "edit", "id": "f_nope"}, "x"]}'
    events = await run(rws, svc, Tools([plan], ["Done."]), listed("never"), "Fix the RFP date")
    assert events[-1]["message"]["planning"]["changes"] == [{"op": "edit", "id": "f_open"}]


async def test_editing_a_fact_in_an_open_conflict_is_sent_back_once(ws, svc):
    assert open_conflict(ctx_of(ws, svc), "f_d1") is not None  # f_d1 and f_d2 disagree
    steps = ["Change [f_d1] to March 5", "Answer"]
    propose = [call("propose_plan", f"p{n}", steps=steps, changes=[{"op": "edit", "id": "f_d1"}]) for n in (1, 2)]
    model = Tools([propose[0]], [propose[1]], [call("edit_fact", "e1", fact_id="f_d1", text="Bids due March 5", values_removed=True)], ["Done."])
    events = await run(ws, svc, model, listed("never"), "Bids are due March 5")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, True, True]
    assert "is part of open conflict" in tools[0]["label"] and "op: resolve, id: q:f_q1" in tools[0]["label"]
    assert ws.state().get("f_d1")["text"] == "Bids due March 5"


async def test_resolving_a_conflict_must_be_listed(ws, svc):
    cid = open_conflict(ctx_of(ws, svc), "f_d1")["id"]
    propose = call("propose_plan", "p1", steps=["Read [f_d1]", "Answer"], changes=[])
    model = Tools([propose], [call("resolve_conflict", "r1", conflict_id=cid, option=0)], ["Left open."])
    events = await run(ws, svc, model, listed("never"), "What about the due date?")
    refused = [e for e in events if e["type"] == "tool"][-1]
    assert not refused["ok"] and "is not in the changes the plan lists" in refused["label"]
    ChatStore(ws.bid).clear()
    ask = await run(ws, svc, Tools([call("propose_plan", "p1", steps=["Resolve it", "Answer"], changes=[{"op": "resolve", "id": cid}])]),
                    listed("risky"), "Go with March 3")
    assert ask[-1]["message"]["planning"]["ask_reason"] == "it resolves a conflict"


async def test_a_conflict_card_click_resolves_its_own_conflict_without_waiting_but_not_another(ws, svc):
    """DECISIONS 7.40 (2026-12-15): the card named the conflict; the note is the last system message the planner sees."""
    from chatkit import Agent, NO_COMPOSE, chat
    from fact_extractor.chat.ask import ConflictTalk

    cid = open_conflict(ctx_of(ws, svc), "f_d1")["id"]

    async def click(changes, conflict_id=cid):
        propose = call("propose_plan", "p1", kind="do", steps=["Close the conflict", "Answer"], changes=changes)
        model = Tools([propose], ["Done."])
        agent = Agent(ws, svc, model, listed("risky"), None, NO_COMPOSE)
        events = [e async for e in chat(agent, "Use March 3", ConflictTalk(conflict_id, None))]
        ChatStore(ws.bid).clear()
        return events[-1]["message"]["planning"], model

    own, model = await click([{"op": "resolve", "id": cid}])
    assert not own.get("ask_reason") and own.get("status") != AWAITING
    explore = next(m for m in model.seen[0] if "Call propose_plan" in str(m["content"]))
    note = next(m for m in model.seen[0] if "This message is about the conflict" in str(m["content"]))
    assert model.seen[0].index(note) < model.seen[0].index(explore)  # the note is in view of the planner, after the user's words
    assert [m["role"] for m in model.seen[0][model.seen[0].index(note) - 1:model.seen[0].index(note)]] == ["user"]
    second = ws.raise_conflict("Support", "two readings", ["f_r1", "f_b1"], options=[{"label": "a"}, {"label": "b"}], source="chat")["id"]
    other, _ = await click([{"op": "resolve", "id": second}])
    assert other["ask_reason"] == "it resolves a conflict"


async def test_a_question_that_rests_on_a_guess_answers_at_once_and_the_reply_says_the_guess(ws, svc):
    guess = "All the requirements means the vendor's duties, not the submission rules."
    propose = call("propose_plan", "p1", kind="question", steps=["List the requirements in [f_r1]", "Answer"], changes=[], assumed=guess)
    final = (await run(ws, svc, Tools([propose], ["Here they are."]), listed("risky"), "List all the requirements"))[-1]["message"]
    assert final["planning"].get("status") != AWAITING and not final["planning"].get("ask_reason") and final["planning"]["assumed"] == guess
    assert final["text"].startswith(f"Taking this to mean: {guess}\n\nPlan:\n") and final["text"].endswith("Here they are.")
    assert "I am assuming" not in final["text"] and PP.ASK_APPROVAL not in final["text"]
    plain = await run(ws, svc, Tools([call("propose_plan", "p2", kind="question", steps=["Read [f_d1]", "Answer"], changes=[])], ["March 3."]),
                      listed("risky"), "When are bids due?")
    assert "Taking this to mean" not in plain[-1]["message"]["text"]  # no guess, no line


async def test_a_check_that_rests_on_a_guess_still_waits_and_asks_to_confirm_it(ws, svc):
    guess = "All the requirements means the vendor's duties."
    propose = call("propose_plan", "p1", kind="check", steps=["List the requirements in [f_r1]", "Answer"], changes=[], assumed=guess)
    final = (await run(ws, svc, Tools([propose]), listed("risky"), "Is the list of requirements complete?"))[-1]["message"]
    assert final["planning"]["status"] == AWAITING and final["planning"]["ask_reason"] == "it rests on a guess about what was meant"
    assert f"I am assuming: {guess}" in final["text"] and final["text"].endswith(PP.ASK_APPROVAL)


def test_a_plan_of_kind_file_never_waits_but_one_that_lists_a_change_does():
    guess = "I take all the requirements to mean every requirement fact"
    assert P.why_ask("risky", [], guess, kind="file") == ""
    assert P.why_ask("risky", [Change("edit", "f_open")], guess, kind="file") == "it rests on a guess about what was meant"
    assert P.why_ask("risky", [Change("edit", "f_open"), Change("delete", "f_x")], "", kind="file") == "it changes 2 facts"
    assert P.why_ask("always", [], guess, kind="file") == "every plan waits"  # the setting still wins
    assert P.why_ask("risky", [], guess, kind="question") == ""  # a question that changes nothing answers, and the reply says the guess
    assert P.why_ask("risky", [Change("edit", "f_open")], guess, kind="question") == "it rests on a guess about what was meant"
    assert P.why_ask("risky", [], guess, kind="check") == "it rests on a guess about what was meant"
    assert P.why_ask("risky", [], guess) == "it rests on a guess about what was meant"  # a plan with no kind stays on the plain path


KINDS = ("question", "do", "correction", "check", "file")
RECORD2 = Change("edit", "f_call", True)
RECORD, BUYER, FACT_A, FACT_B = Change("edit", "f_note", True), Change("delete", "f_rfp", buyer=True), Change("edit", "f_open"), Change("delete", "f_x")
ROW_A, ROW_B, RESOLVE = Change("matrix", "r1"), Change("matrix", "r2"), Change("resolve", "k_1")


@pytest.mark.parametrize("kind", KINDS)
def test_why_ask_for_every_kind_and_reason(kind):
    """Each reason, alone and with an assumption, for each kind: only do and correction drop the counts, and only when nothing is assumed."""
    named = kind in ("do", "correction")
    guess = "the RFP date is meant"
    why = lambda changes, assumed="": P.why_ask("risky", changes, assumed, kind=kind)  # noqa: E731
    record = "it changes a record of what someone said"
    assert why([RECORD]) == ("" if named else record)  # a named change to one record runs; any other kind of message waits
    assert why([RECORD], guess) == record + "; it rests on a guess about what was meant"  # an assumption brings the wait back
    assert why([RECORD, RECORD2]) == record + ("" if named else "; it changes 2 facts")  # two records always wait
    assert why([BUYER]) == "it changes the buyer's own text"  # one fact of a buyer document waits for every kind
    both = "it changes the buyer's own text" if named else "it changes a record of what someone said; it changes the buyer's own text"
    assert why([RECORD, BUYER]) == both + ("" if named else "; it changes 2 facts")
    assert why([RESOLVE]) == "it resolves a conflict"
    assert why([FACT_A]) == ""
    assert why([FACT_A, FACT_B]) == ("" if named else "it changes 2 facts")
    assert why([ROW_A]) == "" and why([ROW_A, ROW_B]) == ("" if named else "it changes 2 matrix rows")
    assert why([FACT_A, FACT_B], guess) == "it changes 2 facts; it rests on a guess about what was meant"  # an assumption brings the counts back
    assert why([ROW_A, ROW_B], guess) == "it changes 2 matrix rows; it rests on a guess about what was meant"
    assert why([], guess) == ("" if kind in ("file", "question") else "it rests on a guess about what was meant")
    assert why([FACT_A], guess) == "it rests on a guess about what was meant"
    assert why([]) == "" and P.why_ask("never", [BUYER, RECORD], guess, kind=kind) == ""
    assert P.why_ask("always", [], "", kind=kind) == "every plan waits"


async def test_a_file_plan_with_a_guess_and_no_listed_change_runs_without_a_yes(ws, svc):
    propose = call("propose_plan", "p1", kind="file", steps=["Find the requirement facts [f_r1]", "Make the table"], changes=[],
                   assumed="All the requirements means every requirement fact.")
    events = await run(ws, svc, Tools([propose], ["Here is the file."]), listed("risky"), "Make a csv of all the requirements")
    planning = events[-1]["message"]["planning"]
    assert planning.get("status") != AWAITING and not planning.get("ask_reason") and planning["assumed"] and planning["kind"] == "file"


async def test_a_change_that_rests_on_a_guess_waits_and_says_what_was_assumed(tmp_path, svc):
    assert P.why_ask("risky", [Change("edit", "f_open")], "the RFP date is meant") == "it rests on a guess about what was meant"
    assert P.why_ask("risky", [], "the RFP date is meant") == "it rests on a guess about what was meant"  # confirm even a read
    assert P.why_ask("never", [Change("edit", "f_open")], "a guess") == ""
    rws = records_ws(tmp_path)
    propose = call("propose_plan", "p1", steps=["Change the date in [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}],
                   assumed="You  mean the RFP's due date, not the date in our note.")
    first = await run(rws, svc, Tools([propose]), listed("risky"), "Change the date to June 17")
    final = first[-1]["message"]
    assert final["planning"]["status"] == AWAITING and final["planning"]["ask_reason"] == "it rests on a guess about what was meant"
    assert final["planning"]["assumed"] == "You mean the RFP's due date, not the date in our note."
    assert final["text"] == ("Plan:\n1. Change the date in [f_open]\n2. Answer\n\n"
                             "I am assuming: You mean the RFP's due date, not the date in our note.\n\n" + PP.ASK_APPROVAL)
    events = await run(rws, svc, Tools([edit("e1", "f_open")], ["Done."]), listed("risky"), "yes")
    assert rws.state().get("f_open")["text"] == "due June 17 (f_open)" and events[-1]["message"]["planning"]["status"] == "approved"


async def test_a_running_plan_can_be_proposed_again_with_a_change_it_left_out(ws, svc):
    cid = open_conflict(ctx_of(ws, svc), "f_d1")["id"]
    first = call("propose_plan", "p1", steps=["Read the conflict", "Answer"], changes=[])
    again = call("propose_plan", "p2", steps=["Resolve the conflict for March 3", "Answer"], changes=[{"op": "resolve", "id": cid}])
    model = Tools([first], [call("resolve_conflict", "r1", conflict_id=cid, option=0)], [again])
    events = await run(ws, svc, model, listed("risky"), "Go with March 3 on the due date conflict")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True, False, True] and "call propose_plan again" in tools[1]["label"]
    final = events[-1]["message"]
    assert final["planning"]["status"] == AWAITING and final["planning"]["ask_reason"] == "it resolves a conflict"
    assert final["text"].endswith(PP.ASK_APPROVAL) and "1. Resolve the conflict for March 3" in final["text"]
    assert ws.state().conflict(cid)["status"] == "open"  # nothing was resolved before the yes
    events = await run(ws, svc, Tools([call("resolve_conflict", "r2", conflict_id=cid, option=0)], ["Resolved."]), listed("risky"), "yes")
    assert ws.state().conflict(cid)["status"] != "open"


async def test_a_plan_proposed_again_runs_on_when_it_need_not_wait(tmp_path, svc):
    rws = records_ws(tmp_path)
    first = call("propose_plan", "p1", steps=["Read [f_open]", "Answer"], changes=[])
    again = call("propose_plan", "p2", steps=["Change [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}])
    model = Tools([first], [edit("e1", "f_open")], [again], [edit("e2", "f_open")], ["Done."])
    events = await run(rws, svc, model, listed("risky"), "The RFP due date is June 17")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, False, True, True]
    assert rws.state().get("f_open")["text"] == "due June 17 (f_open)" and "status" not in events[-1]["message"]["planning"]


# --- a plan's answer must not claim changes no tool made (matrix-confirm, 2026-12-02) ------------------------------------------

DUE = "The RFP due date is June 17"
EDIT_RFP = call("propose_plan", "p1", steps=["Change the due date in [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}])


async def test_an_answer_that_skips_a_listed_change_is_sent_back_once(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([EDIT_RFP], ["It is changed."], [edit("e1", "f_open")], ["Done."])
    events = await run(rws, svc, model, listed("risky"), DUE)
    assert rws.state().get("f_open")["text"] == "due June 17 (f_open)"
    sent = model.seen[2]
    assert sent[-2] == {"role": "assistant", "content": "It is changed."}
    assert sent[-1]["content"] == PP.NOT_MADE.format(ids="f_open")
    assert "Not changed" not in events[-1]["message"]["text"]


async def test_a_change_still_not_made_after_the_send_back_is_said_in_the_reply(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([EDIT_RFP], ["It is changed."], ["It is changed, I promise."], ["(never asked)"])
    events = await run(rws, svc, model, listed("risky"), DUE)
    assert len(model.chat_calls) == 3  # sent back once only
    assert events[-1]["message"]["text"].endswith("It is changed, I promise." + PP.NOT_MADE_NOTE.format(ids="\u201cProposals are due June 10\u201d"))
    assert [e["sent_back"] for e in events_of(rws) if e.get("event") == "unmade_changes"] == [True, False]


async def test_with_a_compose_step_the_false_answer_is_never_shown(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([EDIT_RFP], ["It is changed."], [edit("e1", "f_open")], ["draft"], ["Composed: due June 17."])
    events = await run_chat(rws, svc, model, DUE, listed("risky"), settings=Settings(compose_effort="low"))
    text = events[-1]["message"]["text"]
    assert "It is changed." not in text and text.endswith("Composed: due June 17.")


async def test_a_plan_that_changes_nothing_or_a_turn_with_no_plan_is_never_sent_back(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([call("propose_plan", "p1", steps=["Read [f_open]", "Answer"], changes=[])], ["It is June 10."], ["(never asked)"])
    await run(rws, svc, model, listed("risky"), "When is it due?")
    assert len(model.chat_calls) == 2
    plain = Tools(["It is June 10."], ["(never asked)"])
    await run(rws, svc, plain, None, "When is it due?")
    assert len(plain.chat_calls) == 1


def test_a_restore_or_a_resolve_counts_as_the_change_it_makes(ws, svc):
    ws.edit_fact("f_d1", {"text": "before this turn"}, source="ui")
    ctx = ctx_of(ws, svc)
    ctx.log_start = len(ws.log())
    cid = open_conflict(ctx, "f_d1")["id"]
    ctx.plan, ctx.plan_changes = [Step("Restore and resolve")], {"f_d1", cid, "f_other"}
    assert unmade(ctx) == sorted({"f_d1", cid, "f_other"})
    ws.restore("f_d1", source="chat")
    ws.resolve(cid, 0, source="chat")
    assert {"f_d1", cid} <= made_ids(ctx) and unmade(ctx) == ["f_other"]


async def test_with_a_compose_step_an_answer_that_skips_a_listed_change_is_still_sent_back_whole(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([EDIT_RFP], ["It is ", "changed."], [edit("e1", "f_open")], ["Done."], ["Composed."])
    events = await run_chat(rws, svc, model, DUE, listed("risky"), settings=Settings(compose_effort="low"))
    assert rws.state().get("f_open")["text"] == "due June 17 (f_open)"
    sent = model.seen[2]
    assert sent[-2] == {"role": "assistant", "content": "It is changed."}  # not cut: this answer is added to the conversation
    assert sent[-1]["content"] == PP.NOT_MADE.format(ids="f_open")
    assert events[-1]["message"]["text"].endswith("Composed.") and "Not changed" not in events[-1]["message"]["text"]


async def test_with_a_compose_step_an_answer_after_the_send_back_is_cut_and_the_change_still_said(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([EDIT_RFP], ["It is changed."], ["Promise ", "me."], ["Composed."])
    events = await run_chat(rws, svc, model, DUE, listed("risky"), settings=Settings(compose_effort="low"))
    assert [c.effort for c in model.chat_calls] == [None, None, None, "low"]
    assert events[-1]["message"]["text"].endswith("Composed." + PP.NOT_MADE_NOTE.format(ids="\u201cProposals are due June 10\u201d"))
    assert [e["sent_back"] for e in events_of(rws) if e.get("event") == "unmade_changes"] == [True, False]


def test_a_text_plan_logs_the_change_it_leaves_out(tmp_path):
    from chatkit import ctx_of, summaries
    from ledger_kit import make_ledger

    from fact_extractor.chat.log import TurnLog
    from fact_extractor.chat.tools_plan import plan_changes

    ws = make_ledger(tmp_path)
    ctx = ctx_of(ws, summaries())
    store = ChatStore(ws.bid)
    ctx.tlog = TurnLog(store, store.session())
    assert plan_changes(ctx, [{"op": "edit", "id": "f_nope"}], strict=False) == []
    [dropped] = [e for e in events_of(ws) if e.get("event") == "plan_change_dropped"]
    assert dropped["change"] == {"op": "edit", "id": "f_nope"} and dropped["error"]


# --- the note on the shape of the reply, by the plan's kind (DECISIONS 9.56, stage 4) ----------------------------------


def _read_plan(kind):
    return call("propose_plan", "p1", kind=kind, steps=["Read [f_open]", "Answer"], changes=[])


async def _compose_text(tmp_path, svc, kind):
    rws = records_ws(tmp_path)
    plan = [_read_plan(kind)] if kind else []
    model = Tools(*([plan] if plan else []), [call("get_fact", "g1", fact_id="f_open")], ["draft"], ["Composed."])
    await run_chat(rws, svc, model, DUE, listed("risky") if kind else None, settings=Settings(compose_effort="low"))
    compose = [c for c in model.chat_calls if c.effort == "low"]
    assert len(compose) == 1
    return model.seen[model.chat_calls.index(compose[0])][-1]["content"]


@pytest.mark.parametrize("kind", ["do", "correction"])
async def test_the_compose_call_of_a_do_or_correction_gets_the_change_note(tmp_path, svc, kind):
    said = await _compose_text(tmp_path, svc, kind)
    assert said.startswith(COMPOSE_INSTRUCTION) and said.endswith(" " + COMPOSE_SHAPE_CHANGE)


async def test_the_compose_call_of_a_check_gets_the_check_note(tmp_path, svc):
    said = await _compose_text(tmp_path, svc, "check")
    assert said.startswith(COMPOSE_INSTRUCTION) and said.endswith(" " + COMPOSE_SHAPE_CHECK)


@pytest.mark.parametrize("kind", ["question", "file", None])
async def test_the_compose_call_of_a_question_a_file_or_no_kind_gets_no_note(tmp_path, svc, kind):
    assert await _compose_text(tmp_path, svc, kind) == COMPOSE_INSTRUCTION
