"""The events of a chat turn, their costs, and the old log priced when read. No model is called."""

import pytest
from chatkit import JSON_PLAN, FakeDecisions, ScriptedChat, call, decisions_client, make_ledger, run_chat, summaries, verdict

from fact_extractor.chat import AWAITING, ChatStore, Judge, Planning
from fact_extractor.chat.log import fill_costs
from fact_extractor.llm import ChatUsage
from fact_extractor.llm.cost import CHAT, DECISIONS, estimate


@pytest.fixture
def ledger(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


def kinds(events):
    return [e["event"] for e in events]


async def test_a_turn_logs_message_calls_tools_reply_and_totals(ledger, svc):
    usage = ChatUsage(1000, 800, 20, "m")  # reported last, as the real model does; it never reaches the text
    model = ScriptedChat([call("search", queries=["bids", "questions"]), call("get_fact", "c2", fact_id="f_nope"), usage],
                         ["Done.", usage])
    events = await run_chat(ledger, svc, model, "When are bids due?")
    assert events[-1]["message"]["text"] == "Done."  # usage never reaches the text
    store = ChatStore(ledger.bid)
    log = store.events(store.session())
    assert kinds(log) == ["user_message", "llm_call", "tool", "tool", "llm_call", "assistant_message", "turn_end"]
    assert log[0]["text"] == "When are bids due?"
    first = log[1]
    assert first["purpose"] == "loop" and first["round"] == 1 and first["tools_allowed"] is True
    assert [c["name"] for c in first["tool_calls"]] == ["search", "get_fact"]
    assert first["tool_calls"][0]["args"] == {"queries": ["bids", "questions"]}
    assert (first["input_tokens"], first["cached_tokens"], first["output_tokens"]) == (1000, 800, 20)
    assert log[2]["name"] == "search" and log[2]["ok"] and log[3]["ok"] is False
    assert log[5]["text"] == "Done." and log[5]["tools"] == 2
    totals = log[-1]["totals"]
    assert (totals["llm_calls"], totals["tool_calls"], totals["input_tokens"], totals["cached_tokens"]) == (2, 2, 2000, 1600)
    assert [e["seq"] for e in log] == list(range(1, 8)) and len({e["turn_id"] for e in log}) == 1
    assert store.sessions()[0]["totals"]["llm_calls"] == 2


async def test_planning_turns_log_route_plan_feedback_and_decisions_calls(ledger, svc):
    fake = FakeDecisions(verdict("approve"))
    plan = Planning(Judge(decisions_client(fake)), "always")
    await run_chat(ledger, svc, ScriptedChat([JSON_PLAN]), "Check every deadline", plan)
    await run_chat(ledger, svc, ScriptedChat([call("update_plan", done=[1])], ["All match."]), "go ahead", plan)
    store = ChatStore(ledger.bid)
    log = store.events(store.session())
    first, second = [[e for e in log if e["turn_id"] == t] for t in dict.fromkeys(e["turn_id"] for e in log)]
    assert kinds(first) == ["user_message", "route", "llm_call", "plan", "assistant_message", "turn_end"]
    route = first[1]
    assert route["mode"] == "heavy" and route["source"] == "forced" and "call" not in route
    assert first[2]["purpose"] == "plan_explore" and first[2]["tools_allowed"] is True  # lookups before the plan
    assert first[3]["status"] == AWAITING and len(first[3]["steps"]) == 3
    assert "decisions_calls" not in first[-1]["totals"]  # a new message is not judged
    assert kinds(second)[:5] == ["user_message", "feedback", "route", "plan", "llm_call"]
    fb = second[1]
    assert fb["verdict"] == "approve" and fb["plan"].startswith("Plan:\n1.") and fb["call"]["model"]
    assert second[2]["source"] == "plan"
    assert kinds(second).count("plan") == 2  # the approved plan, then the update after update_plan
    assert second[-2]["planning"]["status"] == "approved" and second[-1]["totals"]["decisions_calls"] == 1


async def test_a_failing_log_never_breaks_the_chat(ledger, svc, monkeypatch):
    def broken(self, sid, events):
        raise OSError("disk full")

    monkeypatch.setattr(ChatStore, "append_events", broken)
    events = await run_chat(ledger, svc, ScriptedChat(["Hi."]))
    assert events[-1]["message"]["text"] == "Hi."


def test_cost_estimates_use_the_price_table():
    # 200K input with 80K cached, 20K output: 120K x $0.10 + 80K x $0.01 + 20K x $0.50 per 1M
    assert estimate(CHAT, "gpt-6-luna", 200_000, cached_tokens=80_000, output_tokens=20_000) == pytest.approx(0.012 + 0.0008 + 0.01)
    # over 272K input: 2x input and cache rates, 1.5x output
    assert estimate(CHAT, "gpt-6-luna", 300_000, cached_tokens=0, output_tokens=1_000) == pytest.approx((300_000 * 0.2 + 1_000 * 0.75) / 1e6)
    assert estimate(DECISIONS, "gpt-6-luna", 1_000_000) == pytest.approx(0.10)
    assert estimate(CHAT, "unknown-model", 1000) is None
    assert estimate(CHAT, "gpt-6-luna", None) is None


async def test_turns_log_estimated_cost(ledger, svc):
    usage = ChatUsage(10_000, 8_000, 500, "gpt-6-luna")
    fake = FakeDecisions(verdict("approve"))
    plan = Planning(Judge(decisions_client(fake)), "always")
    await run_chat(ledger, svc, ScriptedChat([JSON_PLAN, usage]), "Check every deadline", plan)
    await run_chat(ledger, svc, ScriptedChat(["Done.", usage]), "go ahead", plan)
    store = ChatStore(ledger.bid)
    log = store.events(store.session())
    first_call = next(e for e in log if e["event"] == "llm_call")
    llm = (2_000 * 0.10 + 8_000 * 0.01 + 500 * 0.50) / 1e6
    assert first_call["cost_usd"] == pytest.approx(llm)
    feedback = next(e for e in log if e["event"] == "feedback")
    dec = 10 * 0.10 / 1e6  # FakeDecisions reports 10 input tokens
    assert feedback["call"]["cost_usd"] == pytest.approx(dec)
    totals = [e for e in log if e["event"] == "turn_end"][-1]["totals"]
    assert totals["llm_cost_usd"] == pytest.approx(llm) and totals["decisions_cost_usd"] == pytest.approx(dec)
    assert totals["cost_usd"] == pytest.approx(llm + dec)
    assert store.sessions()[0]["totals"]["cost_usd"] == pytest.approx(2 * llm + dec)  # one model call in each of the two turns


def test_events_logged_before_costs_are_priced_when_read():
    old = [
        {"turn_id": "t1", "event": "route", "call": {"model": "gpt-6-luna", "input_tokens": 400}},
        {"turn_id": "t1", "event": "llm_call", "model": "gpt-6-luna", "input_tokens": 2000, "cached_tokens": 1000, "output_tokens": 100},
        {"turn_id": "t1", "event": "turn_end", "totals": {"llm_calls": 1}},
        {"turn_id": "t2", "event": "llm_call", "model": "gpt-6-luna", "input_tokens": 10, "cost_usd": 0.5},  # kept as logged
        {"turn_id": "t2", "event": "turn_end", "totals": {"cost_usd": 0.5}},
        {"turn_id": "t3", "event": "llm_call", "input_tokens": 10},  # no model: not priced
        {"turn_id": "t3", "event": "turn_end", "totals": {}},
    ]
    filled = fill_costs(old)
    llm = (1000 * 0.10 + 1000 * 0.01 + 100 * 0.50) / 1e6
    assert filled[1]["cost_usd"] == pytest.approx(llm)
    assert filled[0]["call"]["cost_usd"] == pytest.approx(400 * 0.10 / 1e6)
    assert filled[2]["totals"]["cost_usd"] == pytest.approx(llm + 4e-5) and filled[2]["cost_added_later"]
    assert filled[4]["totals"] == {"cost_usd": 0.5} and "cost_added_later" not in filled[4]
    assert "cost_usd" not in filled[5] and "cost_usd" not in filled[6]["totals"]
    assert "cost_usd" not in old[1]  # the input is not changed
