"""eval/chat_timing.py: the spend of a conversation by kind of call, read from a session log. No model is called."""

from fact_extractor.eval import chat_timing as T


def llm(turn, purpose, seconds, usd, *calls, text_chars=0):
    return {"event": "llm_call", "turn_id": turn, "purpose": purpose, "seconds": seconds, "cost_usd": usd, "text_chars": text_chars,
            "tool_calls": [{"name": n} for n in calls]}


def tool(turn, name, seconds, ok=True, summary=""):
    return {"event": "tool", "turn_id": turn, "name": name, "seconds": seconds, "ok": ok, "summary": summary}


def end(turn, seconds):
    return {"event": "turn_end", "turn_id": turn, "totals": {"seconds": seconds}}


# turn t1: answered from the lookups. turn t2: a plan carried out, one refused propose_plan, a draft, a tick-only round, a write-up
LOG = [
    {"event": "breakdown", "turn_id": "t1", "parts": []},
    llm("t1", "breakdown", 1.5, 0.0004),
    llm("t1", "plan_explore", 1.0, 0.002, "search"),
    llm("t1", "plan_explore", 1.2, 0.002, "propose_plan"),
    llm("t1", "compose", 1.1, 0.004),
    tool("t1", "search", 1.4),
    {"event": "assistant_message", "turn_id": "t1", "planning": {"note": "answered from the lookups"}},
    end("t1", 7.0),
    llm("t2", "breakdown", 3.0, 0.0005),
    llm("t2", "plan_explore", 2.0, 0.002, "propose_plan"),
    tool("t2", "propose_plan", 0.0, ok=False, summary="a plan that changes facts must list them in `changes`"),
    llm("t2", "plan_explore", 2.0, 0.002, "propose_plan"),
    llm("t2", "loop", 3.0, 0.003, "summarise"),
    llm("t2", "writeup_plan", 10.0, 0.004),
    llm("t2", "writeup_write", 4.0, 0.002),
    tool("t2", "summarise", 15.0),
    llm("t2", "loop", 1.0, 0.001, "update_plan", "update_plan"),
    llm("t2", "loop", 2.4, 0.0006, text_chars=300),
    llm("t2", "compose", 2.0, 0.004),
    {"event": "feedback", "turn_id": "t2", "call": {"seconds": 0.8, "cost_usd": 0.0001}},
    end("t2", 45.0),
]


def test_the_spend_is_grouped_by_what_the_call_was_for():
    t = T.of_events(LOG)
    got = {g: (s.calls, round(s.seconds, 1), round(s.usd, 4)) for g, s in t.spend.items()}
    assert got["breakdown"] == (2, 4.5, 0.0009)
    assert got["explore: lookups"] == (1, 1.0, 0.002)
    assert got["explore: propose"] == (3, 5.2, 0.006)
    assert got["loop: tools"] == (1, 3.0, 0.003)
    assert got["loop: tick only"] == (1, 1.0, 0.001) and got["loop: draft"] == (1, 2.4, 0.0006)
    assert got["compose"] == (2, 3.1, 0.008)
    assert got["judge"] == (1, 0.8, 0.0001)
    assert got["writeup plan"] == (1, 10.0, 0.004) and got["writeup write"] == (1, 4.0, 0.002)


def test_tool_seconds_leave_out_the_writeups_calls_and_the_rest_of_the_turn_is_not_in_a_call():
    t = T.of_events(LOG)
    assert round(t.spend["tools"].seconds, 1) == 2.4  # 1.4 for the search, and 15.0 of summarise less its 14.0 of model calls
    assert t.wall == 52.0 and t.turns == 2
    assert round(t.spend["not in a call or tool"].seconds, 1) == 14.6  # 52.0 less the 37.4 s of calls and tools


def test_the_counts_of_habits():
    t = T.of_events(LOG)
    assert (t.from_lookups, t.drafts, t.tick_only) == (1, 1, 1)
    assert t.refused == {"propose_plan: a plan that changes facts must list them in `changes`": 1}
    assert T.of_events([tool("t", "search", 0.5, ok=False, summary="no")]).refused == {}  # only the plan tools count


def test_conversations_are_added_up_and_the_report_says_the_shares():
    both = T.combine([T.of_events(LOG), T.of_events(LOG)])
    assert both.conversations == 2 and both.turns == 4 and both.wall == 104.0 and both.drafts == 2
    text = T.report(both)
    assert "2 conversations, 4 turns" in text
    assert "writeup plan" in text and "answered from the lookups: 2 of 4 turns" in text
    assert "refused plan-tool calls: 2" in text and "propose_plan: a plan that changes facts" in text
    assert T.report(T.Timing()).endswith("no turn was logged")


def test_a_call_of_another_purpose_is_listed_under_its_own_name():
    t = T.of_events([llm("t", "widget_explore", 2.0, 0.001, "search"), end("t", 3.0)])
    assert "widget_explore" in T.report(t)
