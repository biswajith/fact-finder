"""The chat's plan mode: plans that list their changes, when they wait for a yes, and the feedback judge.
No API call is ever made."""

import json

import pytest
from langchain_openai.decisions import ChoiceAnswer, DecisionResponse, PredicateAnswer, Usage
from test_web_agent import ScriptedChat, call, types
from test_web_agent import svc, ws  # noqa: F401  (fixtures)

from fact_extractor.web import ModelUnavailable
from fact_extractor.web import agent as A
from fact_extractor.web import planning as P

class StubJudge:
    """Always the same verdict on the customer's reply to a plan."""

    def __init__(self, verdict):
        self.verdict = verdict

    async def judge(self, context, plan, reply):
        return P.Feedback(self.verdict, "forced")


def planning(ask="never", verdict="approve"):
    """Every message gets a plan; `ask` says when it waits for a yes (never, risky or always)."""
    return P.Planning(StubJudge(verdict), ask)


async def run(ws, svc, model, plan, text="hello"):
    return [e async for e in A.chat(ws, svc, model, text, plan)]


class Tools(ScriptedChat):
    """A ScriptedChat that also records the tool names offered on each call."""

    def __init__(self, *turns):
        super().__init__(*turns)
        self.tools: list[list[str]] = []

    async def stream(self, messages, tools):
        self.tools.append([t["function"]["name"] for t in tools])
        async for item in super().stream(messages, tools):
            yield item


class FakeDecisions:
    """Stands in for OpenAIDecisions: records each request, answers with a scripted answer or raises."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests: list[dict] = []

    async def ainvoke(self, request):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return DecisionResponse(model="gpt-6-luna", answers={"q": answer}, usage=Usage(input_tokens=10))


def choice(value, options=P.VERDICTS, confidence=0.9):
    rest = (1 - confidence) / (len(options) - 1)
    probs = {m: (confidence if m == value else rest) for m in options}
    return ChoiceAnswer(type="choice", choice=value, probabilities=probs, confidence=confidence)


def verdict(value, confidence=0.9):
    return choice(value, P.VERDICTS, confidence)


JSON_PLAN = '{"steps": ["Find the deadlines", "Check each against the schedule", "Answer"]}'
SHOWN = "Plan:\n1. Find the deadlines\n2. Check each against the schedule\n3. Answer"


# --- the Decisions judge ------------------------------------------------------------------


async def test_the_judge_without_a_key_raises_model_unavailable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ModelUnavailable):
        await P.DecisionsJudge().judge("c", "Plan: 1) x", "yes")


async def test_judge_needs_a_confident_answer_to_approve():
    fake = FakeDecisions(verdict("approve"), verdict("approve", 0.5), RuntimeError("down"), verdict("cancel"))
    judge = P.DecisionsJudge(client=fake)
    assert (await judge.judge("c", "Plan: 1) x", "yes")).verdict == "approve"
    unsure = await judge.judge("c", "Plan: 1) x", "hmm")
    assert (unsure.verdict, unsure.source) == ("revise", "fallback")
    assert (await judge.judge("c", "Plan: 1) x", "yes")).verdict == "revise"  # a failure never approves
    assert (await judge.judge("c", "Plan: 1) x", "stop")).verdict == "cancel"
    req = fake.requests[0]
    assert set(req["questions"]["q"].choices) == set(P.VERDICTS)
    assert [m.content for m in req["input"]][1:] == ["PLAN\nPlan: 1) x", "CUSTOMER REPLY\nyes"]


def test_planning_from_env(monkeypatch):
    monkeypatch.delenv("FACT_EXTRACTOR_CHAT_PLANNING", raising=False)
    monkeypatch.delenv("FACT_EXTRACTOR_CHAT_PLAN_APPROVAL", raising=False)
    default = P.planning_from_env()
    assert default.ask == "risky" and isinstance(default.judge, P.DecisionsJudge)
    for value in ("never", "always", "RISKY"):
        monkeypatch.setenv("FACT_EXTRACTOR_CHAT_PLAN_APPROVAL", value)
        assert P.planning_from_env().ask == value.lower()
    for gone in ("on", "heavy", "off", "sometimes"):  # the values of the older modes are gone
        monkeypatch.setenv("FACT_EXTRACTOR_CHAT_PLAN_APPROVAL", gone)
        with pytest.raises(ValueError, match="risky, always, never"):
            P.planning_from_env()
    monkeypatch.delenv("FACT_EXTRACTOR_CHAT_PLAN_APPROVAL")
    monkeypatch.setenv("FACT_EXTRACTOR_CHAT_PLANNING", "plan")  # the one value that still means what it says
    assert P.planning_from_env().ask == "risky"
    for gone in ("auto", "direct", "light", "heavy", "off"):  # a mode that is gone is refused, not run as another
        monkeypatch.setenv("FACT_EXTRACTOR_CHAT_PLANNING", gone)
        with pytest.raises(ValueError, match="that mode is gone"):
            P.planning_from_env()


# --- the plan helpers ----------------------------------------------------------------------------------


def test_parse_plan_reads_json_or_numbered_lines():
    assert P.parse_plan('Sure. {"steps": ["find deadlines", " ", "answer"]}') == ["find deadlines", "answer"]
    assert P.parse_plan("1. search\n2) edit\n- answer\nnot a step") == ["search", "edit", "answer"]
    assert P.parse_plan("no plan here") == []
    assert len(P.parse_plan(json.dumps({"steps": [f"s{i}" for i in range(30)]}))) == P.MAX_STEPS


def test_update_steps_marks_done_and_revises_the_rest():
    steps = [{"step": s, "done": False} for s in ("a", "b", "c")]
    P.update_steps(steps, [1], ["x", "y"])
    assert steps == [{"step": "a", "done": True}, {"step": "x", "done": False}, {"step": "y", "done": False}]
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
    assert "update_plan" not in [t["function"]["name"] for t in A.TOOL_SPECS]
    assert "propose_plan" not in [t["function"]["name"] for t in A.TOOL_SPECS]
    assert "Call propose_plan" in model.seen[0][-1]["content"]
    assert model.seen[1][-2] == {"role": "assistant", "content": SHOWN}
    assert model.seen[1][-1]["role"] == "system" and "1. Find the deadlines" in model.seen[1][-1]["content"]
    assert model.seen[1][-1]["content"].startswith(P.PLANNING_OVER)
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


def test_an_empty_revise_keeps_the_steps_left():
    steps = [{"step": "a", "done": False}, {"step": "b", "done": False}, {"step": "c", "done": False}]
    assert P.update_steps(steps, [1], []) == [{"step": "a", "done": True}, {"step": "b", "done": False},
                                              {"step": "c", "done": False}]


async def test_a_plan_that_cannot_be_written_runs_as_the_plain_loop(ws, svc):
    model = ScriptedChat(["I will just do it."], ["Still no plan."], ["Answer."])
    events = await run(ws, svc, model, planning("never"))
    final = events[-1]["message"]
    assert final["text"] == "Answer." and "ran without a plan" in final["planning"]["note"] and "steps" not in final["planning"]
    assert "JSON only" in model.seen[1][-1]["content"]  # one more call, no tools, that must write the plan
    assert model.seen[2][-1]["role"] == "user"  # then the plain tool loop: no plan to carry out


async def test_a_plan_gets_more_rounds(ws, svc):
    loop = [[call("search", f"c{i}", query="x")] for i in range(A.PLAN_ROUNDS + 1)]
    events = await run(ws, svc, ScriptedChat(['{"steps": ["search", "answer"]}'], *loop), planning("never"))
    assert sum(1 for e in events if e["type"] == "tool") == A.PLAN_ROUNDS
    assert f"after {A.PLAN_ROUNDS} rounds" in events[-2]["message"]


async def test_update_plan_without_a_plan_is_an_error_for_the_model(ws, svc):
    events = await run(ws, svc, ScriptedChat([call("update_plan", done=[1])], ["ok"]), None)
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is False and "no plan" in tool["label"]


# --- a plan that waits -------------------------------------------------------------------------------------------


async def test_an_approved_plan_runs_its_stored_steps(ws, svc):
    plan = planning("always")
    first = await run(ws, svc, Tools([JSON_PLAN]), plan, "Check every deadline")
    assert first[-1]["message"]["text"] == f"{SHOWN}\n\n{P.ASK_APPROVAL}"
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
    assert [m["content"] for m in model.seen[0][-2:]][0] == P.REVISE_PROMPT
    assert "Call propose_plan" in model.seen[0][-1]["content"]
    final = events[-1]["message"]
    assert final["text"] == f"Plan:\n1. Find the deadlines\n2. Answer\n\n{P.ASK_APPROVAL}"
    assert final["planning"]["status"] == P.AWAITING and final["planning"]["feedback"]["verdict"] == "revise"


async def test_cancel_makes_no_model_call(ws, svc):
    plan = planning("always", "cancel")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Remove the risks")
    model = ScriptedChat()
    events = await run(ws, svc, model, plan, "no, leave it")
    assert model.seen == []
    final = events[-1]["message"]
    assert final["text"] == P.CANCELLED and final["planning"]["status"] == "cancelled"
    assert P.pending_plan(ws.chat()) is None


async def test_new_request_forgets_the_plan_and_gets_a_plan_of_its_own(ws, svc):
    plan = planning("always", "new_request")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "Do a and b")
    events = await run(ws, svc, ScriptedChat(["Let me see."], ["No plan."], ["The deadline is March 3."]), plan, "when is it due?")
    final = events[-1]["message"]
    assert final["text"] == "The deadline is March 3."
    assert final["planning"]["source"] == "forced" and final["planning"]["feedback"]["verdict"] == "new_request"


async def test_only_the_last_message_can_hold_a_waiting_plan():
    asking = {"role": "assistant", "planning": {"mode": "heavy", "status": P.AWAITING, "steps": [{"step": "x", "done": False}]}}
    assert P.pending_plan([asking]).steps == [{"step": "x", "done": False}]
    assert P.pending_plan([asking, {"role": "user"}]) is None
    assert P.pending_plan([{"role": "assistant", "planning": {"mode": "heavy", "status": "approved"}}]) is None
    assert P.pending_plan([]) is None


# --- the judge in the chat --------------------------------------------------------------------------------


async def test_the_judge_sees_recent_conversation_and_state(ws, svc):
    fake = FakeDecisions(verdict("revise"))
    plan = P.Planning(P.DecisionsJudge(client=fake), "always")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "first")
    await run(ws, svc, Tools([JSON_PLAN]), plan, "second")
    context = fake.requests[0]["input"][0].content
    assert "USER: first" in context and "ASSISTANT: Plan:" in context and "facts" in context
    assert fake.requests[0]["input"][1].content.startswith("PLAN\nPlan:")
    assert fake.requests[0]["input"][2].content == "CUSTOMER REPLY\nsecond"


async def test_planning_call_keeps_the_plan_tool_list_but_refuses_tools(ws, svc):
    class Refusing(ScriptedChat):
        async def stream(self, messages, tools, allow_tools=True):
            self.calls = getattr(self, "calls", []) + [([t["function"]["name"] for t in tools], allow_tools)]
            async for item in super().stream(messages, tools):
                yield item

    model = Refusing(["Let me think."], [JSON_PLAN], ["Done."])
    await run(ws, svc, model, planning("never"))
    (explore_tools, explore_allowed), (plan_tools, plan_allowed), (loop_tools, loop_allowed) = model.calls
    assert explore_tools == plan_tools == loop_tools and "update_plan" in plan_tools  # one prefix for every call
    assert (explore_allowed, plan_allowed, loop_allowed) == (True, False, True)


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
    assert final["text"] == f"Plan:\n1. Check [f_d1] against the schedule\n2. Answer\n\n{P.ASK_APPROVAL}"
    assert final["planning"]["status"] == P.AWAITING and "March 5" in final["planning"]["findings"]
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
    assert run_call[-1]["content"].startswith(P.PLANNING_OVER)
    assert "What you found" not in run_call[-1]["content"]  # the lookups themselves are in view
    final = events[-1]["message"]
    assert final["text"].startswith("Plan:\n1. Check [f_d1]") and final["text"].endswith("They differ.")
    assert [s["done"] for s in final["planning"]["steps"]] == [True, False]


async def test_plan_lookups_are_capped_then_only_propose_plan_runs(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(A.EXPLORE_ROUNDS)]
    model = Tools(*lookups, [call("search", "s9", query="y"), PROPOSE])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True] * A.EXPLORE_ROUNDS + [False, True]
    assert "No more lookups" in tools[-2]["label"]
    assert model.seen[-1][-1] == {"role": "system", "content": P.LAST_ROUND}
    assert events[-1]["message"]["planning"]["steps"][0]["step"] == "Check [f_d1] against the schedule"


async def test_a_plan_without_propose_is_written_as_json_with_findings(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(A.EXPLORE_ROUNDS + 1)]
    plan = '{"steps": ["Check [f_d1]", "Answer"], "findings": "[f_d1] is the only deadline."}'
    model = Tools(*lookups, [plan])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    assert sum(1 for e in events if e["type"] == "tool") == A.EXPLORE_ROUNDS + 1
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
    fb = await P.DecisionsJudge(client=FakeDecisions(verdict("approve"))).judge("c", "plan", "yes")
    assert set(fb.record()["probabilities"]) == set(P.VERDICTS)
    assert fb.call["response"]["model"] == "gpt-6-luna"
    assert fb.call["response"]["answers"]["q"]["confidence"] == 0.9


async def test_planning_can_end_with_a_question_instead_of_a_plan(ws, svc):
    ask = call("propose_plan", "q1", question="Which limit do you mean: the general liability per occurrence or the auto liability?")
    model = Tools([call("search", "s1", query="liability")], [ask])
    events = await run(ws, svc, model, planning("always"), "The liability limit should be $2M")
    final = events[-1]["message"]
    assert final["text"].startswith("Which limit do you mean")
    assert final["planning"]["question"].startswith("Which limit") and "status" not in final["planning"]
    assert "asked the customer" in final["planning"]["note"] and not final["planning"].get("steps")
    assert P.pending_plan(ws.chat()) is None  # the answer is routed like any new message, not judged as approval

    model = Tools([JSON_PLAN])  # the customer's answer gets a plan of its own
    events = await run(ws, svc, model, planning("always"), "the per occurrence one")
    assert events[-1]["message"]["planning"]["status"] == P.AWAITING


async def test_planning_question_in_one_turn_runs_nothing(ws, svc):
    model = Tools([call("propose_plan", question="Which deadline do you mean?")])
    events = await run(ws, svc, model, planning("never"), "Move the deadline")
    assert len(model.seen) == 1 and events[-1]["message"]["text"] == "Which deadline do you mean?"


async def test_json_plan_fallback_can_ask_a_question(ws, svc):
    lookups = [[call("search", f"s{i}", query="x")] for i in range(A.EXPLORE_ROUNDS + 1)]
    model = Tools(*lookups, ['{"question": "Which of the two dates?"}'])
    events = await run(ws, svc, model, planning("always"), "Fix the date")
    assert events[-1]["message"]["text"] == "Which of the two dates?"


def test_step_id_problems():
    known = {"f_d1", "f_d2", "f_d3", "f_d4", "f_d5"}
    assert P.step_id_problems(["Check [f_d1] and [f_d2]", "Answer"], known) == []
    assert "f_zz9, which no tool returned" in P.step_id_problems(["Check [f_zz9]"], known)[0]
    assert "[f_d1, f_d2]" in P.step_id_problems(["Check [f_d1, f_d2]"], known)[0]
    assert "[q:f_d1]" in P.step_id_problems(["Check [q:f_d1]"], known)[0]
    many = P.step_id_problems(["Read " + " ".join(f"[{i}]" for i in sorted(known))], known)
    assert many == [f"step 1 names 5 facts; name at most {P.MAX_STEP_IDS} and put the rest in findings"]


async def test_propose_plan_with_bad_ids_goes_back_to_the_model(ws, svc):
    bad = call("propose_plan", "p1", steps=["Check [f_nope] and [f_d1, f_d2]", "Answer"], changes=[])
    model = Tools([bad], [PROPOSE])
    events = await run(ws, svc, model, planning("always"), "Check every deadline")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, True]
    assert "f_nope, which no tool returned" in tools[0]["label"]
    assert events[-1]["message"]["planning"]["steps"][0]["step"] == "Check [f_d1] against the schedule"


def records_ws(tmp_path):
    """A bid with one RFP fact, one fact from our notes and one from a call, all stating the same date."""
    from test_web_agent import bid_fact
    from fact_extractor.web.workspace import Workspace

    folder = tmp_path / "runs" / "_bids" / "b1"
    folder.mkdir(parents=True)
    facts = [bid_fact("f_rfp", 1, 1, "Proposals are due June 10", 1, "Schedule", cat="D"),
             bid_fact("f_note", 3, 1, "We plan to submit by June 10", 1, "Plan", cat="D"),
             bid_fact("f_call", 4, 1, "The buyer said proposals are due June 10", 1, "Call", cat="D", side="buyer")]
    (folder / "facts.json").write_text(json.dumps(facts))
    (folder / "bid.json").write_text(json.dumps({"bid_id": "b1", "documents": [
        {"no": 1, "playbook": "rfp", "file_name": "rfp.pdf"}, {"no": 3, "playbook": "deal-notes", "file_name": "n.md"},
        {"no": 4, "playbook": "call-transcript", "file_name": "call.json"}]}))
    return Workspace(folder / "facts.json")


def test_facts_from_calls_and_our_notes_are_records(tmp_path):
    rws = records_ws(tmp_path)
    assert [A.is_record(rws, rws.state().get(i)) for i in ("f_rfp", "f_note", "f_call")] == [False, True, True]


# --- asking decided from what the plan changes ---------------------------------------------


def listed(ask, verdict="approve"):
    return planning(ask, verdict)


def edit(cid, fid):
    return call("edit_fact", cid, fact_id=fid, text=f"due June 17 ({fid})", values_removed=True, reason="r")


def test_risky_asks_for_records_several_facts_and_conflicts():
    rfp, note = {"op": "edit", "id": "f_rfp"}, {"op": "edit", "id": "f_note", "record": True}
    assert P.why_ask("risky", []) == "" and P.why_ask("risky", [rfp]) == "" and P.why_ask("never", [rfp, note]) == ""
    assert P.why_ask("risky", [note]) == "it changes a record of what someone said"
    assert P.why_ask("risky", [rfp, {"op": "delete", "id": "f_x"}]) == "it changes 2 facts"
    assert P.why_ask("risky", [{"op": "resolve", "id": "k_1"}]) == "it resolves a conflict"
    assert P.why_ask("always", []) == "every plan waits"
    with pytest.raises(ValueError, match="unknown ask setting"):
        P.Planning(None, "sometimes")


async def test_a_listed_plan_runs_at_once_and_only_its_listed_changes_run(tmp_path, svc):
    rws = records_ws(tmp_path)
    propose = call("propose_plan", "p1", steps=["Change the due date in [f_rfp]", "Answer"], changes=[{"op": "edit", "id": "f_rfp"}])
    model = Tools([propose], [edit("e1", "f_rfp"), edit("e2", "f_note")], ["Done."])
    events = await run(rws, svc, model, listed("risky"), "The RFP due date is June 17")
    assert "In changes, list every fact" in model.seen[0][-1]["content"] and "changes" in str(A.PLAN_TOOL_SPECS[-1])
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, True, False]
    refused = [e for e in events if e["type"] == "tool" and not e["ok"]][0]
    assert "[f_note] is not in the changes the plan lists" in refused["label"]
    record = events[-1]["message"]["planning"]
    assert record["changes"] == [{"op": "edit", "id": "f_rfp"}] and "status" not in record and "ask_reason" not in record
    assert rws.state().get("f_rfp")["text"] == "due June 17 (f_rfp)" and "June 17" not in rws.state().get("f_note")["text"]


async def test_a_plan_that_changes_nothing_never_waits_under_risky(tmp_path, svc):
    rws = records_ws(tmp_path)
    model = Tools([call("propose_plan", "p1", steps=["Read [f_rfp]", "Answer"], changes=[])], ["It is June 10."])
    events = await run(rws, svc, model, listed("risky"), "When is it due?")
    final = events[-1]["message"]
    assert final["text"].endswith("It is June 10.") and final["planning"]["changes"] == [] and "status" not in final["planning"]
    again = tmp_path / "again"
    again.mkdir()
    waits = await run(records_ws(again), svc, Tools([call("propose_plan", "p1", steps=["Read [f_rfp]", "Answer"], changes=[])]),
                      listed("always"), "When is it due?")
    assert waits[-1]["message"]["planning"]["status"] == P.AWAITING


async def test_a_plan_that_changes_a_record_waits_then_runs_what_it_listed(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = listed("risky")
    propose = call("propose_plan", "p1", steps=["Change [f_rfp]", "Change our note [f_note]", "Answer"],
                   changes=[{"op": "edit", "id": "f_rfp"}, {"op": "edit", "id": "f_note"}])
    first = await run(rws, svc, Tools([propose]), plan, "Proposals are now due June 17, update our note too")
    record = first[-1]["message"]["planning"]
    assert record["status"] == P.AWAITING and first[-1]["message"]["text"].endswith(P.ASK_APPROVAL)
    assert record["ask_reason"] == "it changes a record of what someone said; it changes 2 facts"
    assert record["changes"][1] == {"op": "edit", "id": "f_note", "record": True}
    assert "June 17" not in rws.state().get("f_rfp")["text"]  # nothing ran
    events = await run(rws, svc, Tools([edit("e1", "f_rfp"), edit("e2", "f_note"), edit("e3", "f_call")], ["Done."]), plan, "yes")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, True, False]
    assert rws.state().get("f_note")["text"] == "due June 17 (f_note)"
    other = tmp_path / "never"
    other.mkdir()
    never = records_ws(other)
    model = Tools([propose], [edit("e2", "f_note")], ["Done."])
    events = await run(never, svc, model, listed("never"), "Proposals are now due June 17, update our note too")
    assert events[-1]["message"]["planning"].get("status") is None and never.state().get("f_note")["text"] == "due June 17 (f_note)"


async def test_a_listed_plan_must_give_its_changes_and_real_ids(tmp_path, svc):
    rws = records_ws(tmp_path)
    steps = ["Change [f_rfp]", "Answer"]
    model = Tools([call("propose_plan", "p1", steps=steps)],
                  [call("propose_plan", "p2", steps=steps, changes=[{"op": "edit", "id": "f_nope"}])],
                  [call("propose_plan", "p3", steps=steps, changes=[{"op": "edit", "id": "f_rfp"}])], ["Done."])
    events = await run(rws, svc, model, listed("never"), "Fix the RFP date")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, False, True]
    assert "give changes" in tools[0]["label"] and "no fact f_nope" in tools[1]["label"]


async def test_a_plan_written_as_text_keeps_the_changes_that_are_right(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = '{"steps": ["Change [f_rfp]", "Answer"], "changes": [{"op": "edit", "id": "f_rfp"}, {"op": "edit", "id": "f_nope"}, "x"]}'
    events = await run(rws, svc, Tools([plan], ["Done."]), listed("never"), "Fix the RFP date")
    assert events[-1]["message"]["planning"]["changes"] == [{"op": "edit", "id": "f_rfp"}]


async def test_editing_a_fact_in_an_open_conflict_is_sent_back_once(ws, svc):
    assert A._open_conflict(A.Ctx(ws, svc, []), "f_d1") is not None  # f_d1 and f_d2 disagree
    steps = ["Change [f_d1] to March 5", "Answer"]
    propose = [call("propose_plan", f"p{n}", steps=steps, changes=[{"op": "edit", "id": "f_d1"}]) for n in (1, 2)]
    model = Tools([propose[0]], [propose[1]], [call("edit_fact", "e1", fact_id="f_d1", text="Bids due March 5", values_removed=True)], ["Done."])
    events = await run(ws, svc, model, listed("never"), "Bids are due March 5")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [False, True, True]
    assert "is part of open conflict" in tools[0]["label"] and "resolve_conflict" in tools[0]["label"]
    assert ws.state().get("f_d1")["text"] == "Bids due March 5"


async def test_resolving_a_conflict_must_be_listed(ws, svc):
    cid = A._open_conflict(A.Ctx(ws, svc, []), "f_d1")["id"]
    propose = call("propose_plan", "p1", steps=["Read [f_d1]", "Answer"], changes=[])
    model = Tools([propose], [call("resolve_conflict", "r1", conflict_id=cid, option=0)], ["Left open."])
    events = await run(ws, svc, model, listed("never"), "What about the due date?")
    refused = [e for e in events if e["type"] == "tool"][-1]
    assert not refused["ok"] and "is not in the changes the plan lists" in refused["label"]
    ws.clear_chat()
    ask = await run(ws, svc, Tools([call("propose_plan", "p1", steps=["Resolve it", "Answer"], changes=[{"op": "resolve", "id": cid}])]),
                    listed("risky"), "Go with March 3")
    assert ask[-1]["message"]["planning"]["ask_reason"] == "it resolves a conflict"


async def test_a_change_that_rests_on_a_guess_waits_and_says_what_was_assumed(tmp_path, svc):
    assert P.why_ask("risky", [{"op": "edit", "id": "f_rfp"}], "the RFP date is meant") == "it rests on a guess about what was meant"
    assert P.why_ask("risky", [], "the RFP date is meant") == ""  # nothing changes: answer, do not ask
    assert P.why_ask("never", [{"op": "edit", "id": "f_rfp"}], "a guess") == ""
    rws = records_ws(tmp_path)
    propose = call("propose_plan", "p1", steps=["Change the date in [f_rfp]", "Answer"], changes=[{"op": "edit", "id": "f_rfp"}],
                   assumed="You  mean the RFP's due date, not the date in our note.")
    first = await run(rws, svc, Tools([propose]), listed("risky"), "Change the date to June 17")
    final = first[-1]["message"]
    assert final["planning"]["status"] == P.AWAITING and final["planning"]["ask_reason"] == "it rests on a guess about what was meant"
    assert final["planning"]["assumed"] == "You mean the RFP's due date, not the date in our note."
    assert final["text"] == ("Plan:\n1. Change the date in [f_rfp]\n2. Answer\n\n"
                             "I am assuming: You mean the RFP's due date, not the date in our note.\n\n" + P.ASK_APPROVAL)
    events = await run(rws, svc, Tools([edit("e1", "f_rfp")], ["Done."]), listed("risky"), "yes")
    assert rws.state().get("f_rfp")["text"] == "due June 17 (f_rfp)" and events[-1]["message"]["planning"]["status"] == "approved"


def test_the_rules_put_information_where_the_customer_says():
    assert "a note they ask for on a fact is an edit of that fact's note, not a new fact" in A.SYSTEM_PROMPT
    assert "unless the customer asks for it as a note on this fact" in A.BY_NAME["edit_fact"].description


async def test_a_running_plan_can_be_proposed_again_with_a_change_it_left_out(ws, svc):
    cid = A._open_conflict(A.Ctx(ws, svc, []), "f_d1")["id"]
    first = call("propose_plan", "p1", steps=["Read the conflict", "Answer"], changes=[])
    again = call("propose_plan", "p2", steps=["Resolve the conflict for March 3", "Answer"], changes=[{"op": "resolve", "id": cid}])
    model = Tools([first], [call("resolve_conflict", "r1", conflict_id=cid, option=0)], [again])
    events = await run(ws, svc, model, listed("risky"), "Go with March 3 on the due date conflict")
    tools = [e for e in events if e["type"] == "tool"]
    assert [e["ok"] for e in tools] == [True, False, True] and "call propose_plan again" in tools[1]["label"]
    final = events[-1]["message"]
    assert final["planning"]["status"] == P.AWAITING and final["planning"]["ask_reason"] == "it resolves a conflict"
    assert final["text"].endswith(P.ASK_APPROVAL) and "1. Resolve the conflict for March 3" in final["text"]
    assert ws.state().conflict(cid)["status"] == "open"  # nothing was resolved before the yes
    events = await run(ws, svc, Tools([call("resolve_conflict", "r2", conflict_id=cid, option=0)], ["Resolved."]), listed("risky"), "yes")
    assert ws.state().conflict(cid)["status"] != "open"


async def test_a_plan_proposed_again_runs_on_when_it_need_not_wait(tmp_path, svc):
    rws = records_ws(tmp_path)
    first = call("propose_plan", "p1", steps=["Read [f_rfp]", "Answer"], changes=[])
    again = call("propose_plan", "p2", steps=["Change [f_rfp]", "Answer"], changes=[{"op": "edit", "id": "f_rfp"}])
    model = Tools([first], [edit("e1", "f_rfp")], [again], [edit("e2", "f_rfp")], ["Done."])
    events = await run(rws, svc, model, listed("risky"), "The RFP due date is June 17")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [True, False, True, True]
    assert rws.state().get("f_rfp")["text"] == "due June 17 (f_rfp)" and "status" not in events[-1]["message"]["planning"]
