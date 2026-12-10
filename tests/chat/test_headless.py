"""The headless turn (chat/headless.py): a card written with the chat's own machine and no person in it. The model is scripted."""

import asyncio
import json

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import Agent, ChatStore
from fact_extractor.chat.card_cites import card_cites
from fact_extractor.chat.headless import CARD_TOOLS, HeadlessSpec, HeadlessTurn, RunLog, bid_contents
from fact_extractor.chat.prompt import CARD_TURN, system_prompt
from fact_extractor.chat.tools import PLAN_TOOL_SPECS, TOOL_SPECS, TOOLS, checked_offer, offered_reads, offered_specs, READ_TOOLS
from fact_extractor.llm import Scripted
from fact_extractor.chat.holder import ModelHolder

FACTS = [
    fact("f_u1", "S", "The service has 1,200 users in 2025", [cite("p1.1", 1, "1,200 users in 2025.")]),
    fact("f_u2", "S", "Users grow to 2.5k in 2026", [cite("p1.2", 1, "Around 2.5k users in 2026.")]),
]
ROWS = [{"cells": ["2025", "1,200 users"], "fact_ids": ["f_u1"]},
        {"cells": ["2026", "3,000 users"], "fact_ids": ["f_u2"]}]  # 3,000 is in no fact: the row is dropped


class Writer(ScriptedChat):
    """Search, then table, then an answer that ends with the table's own marker (its ID is not known in advance)."""

    async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def]
        if len(self.chat_calls) == 2:
            self.turns.append(["Users in 2025: 1,200 [f_u1].\n", json.loads(messages[-1]["content"])["marker"]])
        async for item in super().stream(messages, tools, **kw):
            yield item


def _svc() -> ModelHolder:
    return ModelHolder(Scripted(completions=lambda system, user: json.dumps({"title": "Users by year", "rows": ROWS})))


def _agent(ledger, model) -> Agent:  # type: ignore[no-untyped-def]
    return Agent(ledger, _svc(), model, settings=NO_COMPOSE)


def _spec(ledger, tmp_path, message="Show the users by year.", **kw) -> HeadlessSpec:  # type: ignore[no-untyped-def]
    log = RunLog(ledger.bid.folder / "cards" / "users.jsonl", "run_1")
    return HeadlessSpec(system_prompt(), message, log, **{"context": [CARD_TURN], "plan": False, **kw})


def _chat_files(ledger) -> list[str]:  # type: ignore[no-untyped-def]
    return sorted(p.name for p in ChatStore(ledger.bid).folder.glob("*")) if ChatStore(ledger.bid).folder.is_dir() else []


def _log(ledger) -> list[dict]:  # type: ignore[no-untyped-def]
    return [json.loads(line) for line in (ledger.bid.folder / "cards" / "users.jsonl").read_text().splitlines()]


async def test_a_card_turn_searches_makes_a_table_and_answers_with_its_marker(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = Writer([call("search", query="users")], [call("table", about="users by year", columns=["Year", "Users"], fact_ids=["f_u1", "f_u2"])])
    seen: list[dict] = []
    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, progress=seen.append)).run()
    assert result.ok and result.error == "" and ledger.log() == []
    assert [s["name"] for s in result.steps] == ["search", "table"] and all(s["ok"] for s in result.steps)
    assert result.text.startswith("Users in 2025: 1,200 [f_u1].") and "[[table:t_" in result.text
    cites = card_cites(result.text, {f["fact_id"]: f for f in FACTS}, ledger.bid.paths)
    assert cites.cited == ("f_u1",) and cites.unchecked == ()  # the dropped row's fact is not cited
    assert [e["type"] for e in seen if e["type"] == "tool"] == ["tool", "tool"] and seen[-1]["type"] == "done"
    assert model.tools[0] == [n for n in (t.name for t in TOOLS) if n in CARD_TOOLS]  # the offered tools only, in the chat's order
    assert not {"edit_fact", "add_fact", "delete_fact", "set_value", "ask_customer", "change_overview"} & set(model.tools[0])
    assert model.seen[0][0]["content"] == system_prompt() and model.seen[0][1]["content"] == CARD_TURN


async def test_a_card_turn_never_touches_the_bids_chat_and_writes_its_own_log(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    await HeadlessTurn(_agent(ledger, ScriptedChat(["Nothing stated."])), _spec(ledger, tmp_path)).run()
    assert _chat_files(ledger) == []  # no session, no current.json
    events = _log(ledger)
    assert events[0]["message"]["role"] == "user" and events[0]["message"]["session_id"] == "run_1"
    assert [e.get("event") for e in events if "event" in e][-1] == "turn_end"
    assert events[-1]["event"] == "message" or events[-2]["event"] == "assistant_message"


async def test_a_tool_that_is_not_offered_is_refused_naming_only_those_that_are(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("edit_fact", fact_id="f_u1", text="x", reason="r")], ["Done."])
    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, offered=("search", "get_fact"))).run()
    assert [s["ok"] for s in result.steps] == [False]
    refusal = json.loads(model.seen[1][-1]["content"])["error"]
    assert refusal == "edit_fact is not offered in this turn. The tools offered are: get_fact, search. Use only those."
    assert ledger.log() == []
    unknown = ScriptedChat([call("nope")], ["Done."])
    await HeadlessTurn(_agent(ledger, unknown), _spec(ledger, tmp_path, offered=("search",))).run()
    assert "nope is not offered" in json.loads(unknown.seen[1][-1]["content"])["error"]


async def test_the_caller_can_offer_write_tools_and_the_entries_written_are_listed(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    edit = call("edit_fact", fact_id="f_u1", text="The service has 1,300 users in 2025", reason="corrected")
    result = await HeadlessTurn(_agent(ledger, ScriptedChat([edit], ["Changed it."])),
                                _spec(ledger, tmp_path, offered=("search", "edit_fact"))).run()
    assert result.ok and [e["op"] for e in ledger.log()] == ["edit"]
    assert _chat_files(ledger) == []


async def test_a_guard_of_the_caller_refuses_a_call(tmp_path):
    from fact_extractor.chat.ctx import Ctx
    from fact_extractor.chat.errors import ToolError

    ledger = make_ledger(tmp_path, FACTS)
    agent = _agent(ledger, ScriptedChat([call("edit_fact", fact_id="f_u1", text="The service has 1,300 users in 2025", reason="r")], ["No."]))

    def guard(name: str, args: dict) -> None:
        raise ToolError(f"{name} may not touch {args['fact_id']}")

    ctx = Ctx(ledger, agent.holder, guard=guard)
    result = await HeadlessTurn(agent, _spec(ledger, tmp_path, offered=("edit_fact",), ctx=ctx)).run()
    assert ledger.log() == [] and result.steps[0]["summary"] == "error: edit_fact may not touch f_u1"


async def test_a_question_nobody_can_answer_ends_the_turn_as_failed_with_the_question(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat(["no plan"], ['{"question": "Which lot do you mean?"}'])
    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, plan=True)).run()
    assert not result.ok and result.error == "Which lot do you mean?" and result.text == ""
    assert _chat_files(ledger) == [] and _log(ledger)[-1]["event"] == "turn_end"
    assert _log(ledger)[-1]["error"] == "Which lot do you mean?"


async def test_planning_in_a_card_turn_never_waits_for_approval(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    plan = '{"steps": ["Find the users"], "findings": "", "changes": [{"op": "edit", "id": "f_u1"}, {"op": "edit", "id": "f_u2"}]}'
    model = ScriptedChat([plan], ["The users are listed [f_u1]."])  # two edits would make the chat ask: here nothing does
    seen: list[dict] = []
    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, plan=True, progress=seen.append)).run()
    assert result.ok and result.text == "The users are listed [f_u1]." and result.planning == "Plan:\n1. Find the users"
    assert {"type": "progress", "name": "plan", "text": "Plan:\n1. Find the users"} in seen  # shown to a watcher, not kept in the card
    assert "propose_plan" in model.tools[0] and "update_plan" in model.tools[0] and "edit_fact" not in model.tools[0]


async def test_the_round_limit_stops_the_turn(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat(*[[call("search", f"c{i}", query="users")] for i in range(2)], ["Partial."])
    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, rounds=2)).run()
    assert result.error == "Stopped after 2 rounds of tool calls." and result.text == ""
    assert len(result.steps) == 2 and len(model.chat_calls) == 3


async def test_a_card_turn_stores_no_report(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("search", query="users")], ["Users in 2025: 1,200 [f_u1]."])

    def other_writer(event) -> None:  # type: ignore[no-untyped-def]
        if event.get("type") == "tool" and not ledger.log():
            ledger.edit_fact("f_u1", {"text": "The service has 1,300 users in 2025"}, source="chat")

    result = await HeadlessTurn(_agent(ledger, model), _spec(ledger, tmp_path, progress=other_writer)).run()
    assert result.ok and [e["op"] for e in ledger.log()] == ["edit"]
    stored = [e["message"] for e in _log(ledger) if e.get("event") == "message" and e["message"].get("role") == "assistant"]
    assert len(stored) == 1 and "report" not in stored[0]


async def test_cancelling_the_turn_ends_its_log_and_leaves_the_chat_alone(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    started = asyncio.Event()

    class Hangs(ScriptedChat):
        async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def]
            started.set()
            await asyncio.Event().wait()
            yield "never"

    task = asyncio.ensure_future(HeadlessTurn(_agent(ledger, Hangs()), _spec(ledger, tmp_path)).run())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert _log(ledger)[-1]["event"] == "turn_end" and _log(ledger)[-1]["error"] == "cancelled"
    assert _chat_files(ledger) == [] and ledger.log() == []


async def test_a_model_that_fails_ends_the_turn_with_the_error(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    result = await HeadlessTurn(_agent(ledger, ScriptedChat(RuntimeError("down"))), _spec(ledger, tmp_path)).run()
    assert not result.ok and "down" in result.error and result.text == ""


def test_the_contents_page_is_a_list_of_messages(tmp_path):
    assert bid_contents(_agent(make_ledger(tmp_path, FACTS), ScriptedChat())) == []


# --- the chat itself is unchanged -------------------------------------------------------------------


def test_the_chats_tool_lists_are_the_same_objects_when_nothing_is_offered():
    assert offered_specs(None, False) is TOOL_SPECS and offered_specs(None, True) is PLAN_TOOL_SPECS
    assert offered_reads(None) is READ_TOOLS
    assert [s["function"]["name"] for s in offered_specs(frozenset(CARD_TOOLS), True)][-2:] == ["update_plan", "propose_plan"]


def test_only_tools_that_exist_and_need_no_person_can_be_offered():
    assert checked_offer(["search", "table"]) == frozenset({"search", "table"})
    with pytest.raises(ValueError, match="cannot offer ask_customer, nope"):
        checked_offer(["search", "ask_customer", "nope"])
    assert set(CARD_TOOLS) <= {t.name for t in TOOLS}


async def test_the_chat_still_keeps_its_session_and_its_tool_list(tmp_path):
    from chatkit import run_chat, summaries

    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat(["Hi."])
    await run_chat(ledger, summaries(), model)
    assert model.tools[0] == [t["function"]["name"] for t in TOOL_SPECS]
    assert [m["role"] for m in ChatStore(ledger.bid).messages()] == ["user", "assistant"]
