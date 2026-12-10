"""chat/timing.py: the spend of a conversation by kind of call, read from a session log. No model is called."""

from fact_extractor.chat import timing as T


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


def test_one_turn_has_its_own_timing():
    t = T.of_turn(LOG, "t1")
    assert (t.turns, t.wall, t.from_lookups, t.drafts) == (1, 7.0, 1, 0)
    assert round(t.spend["breakdown"].seconds, 1) == 1.5 and round(t.spend["tools"].seconds, 1) == 1.4
    assert round(t.spend["not in a call or tool"].seconds, 1) == round(7.0 - (1.5 + 1.0 + 1.2 + 1.1 + 1.4), 1)
    assert T.of_turn(LOG, "t2").refused and not T.of_turn(LOG, "t1").refused


def test_first_words_come_after_every_call_and_tool_before_compose_plus_its_first_token():
    turn = [llm("t", "breakdown", 5.2, 0), tool("t", "search", 1.3), llm("t", "plan_explore", 1.3, 0, "search"),
            llm("t", "plan_explore", 2.5, 0, "propose_plan"), llm("t", "loop", 1.1, 0, "update_plan"),
            {**llm("t", "compose", 2.7, 0), "first_token_seconds": 0.6}, end("t", 14.2)]
    assert round(T.first_words_at(turn, "t") or 0, 3) == 12.0  # 5.2 + 1.3 + 1.3 + 2.5 + 1.1 + 0.6
    assert T.first_words_at([llm("t", "breakdown", 1.0, 0), end("t", 2.0)], "t") is None  # no compose call
    assert T.first_words_at([llm("t", "compose", 1.0, 0), end("t", 2.0)], "t") is None  # it streamed nothing
    assert T.first_words_at(turn, "other") is None


def test_the_summary_tools_seconds_and_a_judge_call_before_compose_are_counted_once():
    turn = [{"event": "feedback", "turn_id": "t", "call": {"seconds": 0.8}}, llm("t", "writeup_plan", 10.0, 0),
            llm("t", "writeup_write", 4.0, 0), tool("t", "summarise", 15.0), {**llm("t", "compose", 2.0, 0), "first_token_seconds": 0.5}]
    assert round(T.first_words_at(turn, "t") or 0, 3) == 16.3  # 0.8 + 15.0 + 0.5, the two writeup calls inside the tool


def step(purpose, *calls, **more):
    return T.step_label({**llm("t", purpose, 1.0, 0, *calls), **more})


def test_every_group_has_a_label_and_a_line_and_a_step_is_named_from_the_same_table():
    assert set(T.GROUPS) == set(T.ORDER) and all(label and about for label, about in T.GROUPS.values())
    assert T.GROUPS["breakdown"][0] == "Splitting the question"
    assert T.step_label({"event": "llm_call", "purpose": "winners"}) == "Following a replaced fact"
    assert T.step_label({"event": "llm_call", "purpose": "plan_heavy"}) == "Writing the plan without tools"
    assert step("breakdown") == "Splitting the question"
    assert step("plan_explore", "search", round=1) == "Looking things up, round 1"
    assert step("plan_explore", "propose_plan", round=2) == "Writing the plan, round 2"
    assert step("loop", "update_plan", round=3) == "Only ticking steps off"
    assert step("loop", "chart", round=3) == "Carrying out the plan, round 3"
    assert step("compose") == "Writing the answer" and step("widget_explore") == "widget_explore"


def test_group_rows_hold_label_share_and_dollars_and_leave_out_an_unused_group():
    rows = {r["group"]: r for r in T.group_rows(T.of_events(LOG))}
    assert rows["breakdown"]["label"] == "Splitting the question" and rows["breakdown"]["about"]
    assert rows["breakdown"]["calls"] == 2 and rows["breakdown"]["seconds"] == 4.5 and rows["breakdown"]["usd"] == 0.0009
    assert round(float(rows["breakdown"]["share"]), 4) == round(4.5 / 52.0, 4)  # type: ignore[arg-type]
    assert list(rows)[:2] == ["breakdown", "explore: lookups"] and "judge" in rows
    small = {r["group"] for r in T.group_rows(T.of_events([llm("t", "breakdown", 1.0, 0), end("t", 1.0)]))}
    assert "breakdown" in small and "judge" not in small


# The first outline build of the real session s_cab25a508376 (190.3 s): the `outline` tool (181.8 s) made 47 model calls inside it, many at once.
OUTLINE = [
    llm("t", "breakdown", 2.3, 0.0), llm("t", "plan_explore", 1.9, 0.0, "propose_plan"), llm("t", "loop", 0.9, 0.0, "outline"),
    llm("t", "outline_find", 22.0, 0.01), llm("t", "outline_plan", 140.0, 0.1), llm("t", "outline_plan", 123.9, 0.1), llm("t", "outline_review", 109.9, 0.05),
    tool("t", "outline", 181.8),
    llm("t", "loop", 0.9, 0.0, "update_plan"), llm("t", "loop", 0.7, 0.0, text_chars=3), llm("t", "compose", 1.3, 0.0),
    end("t", 190.3),
]


def test_calls_made_inside_a_tool_are_shown_but_not_counted_in_the_turns_time():
    t = T.of_events(OUTLINE)
    assert round(t.accounted(), 1) == 189.8  # the turn's own calls and the tool: not the 395.8 s of calls the tool made at the same time
    assert round(t.spend["outline_plan"].seconds, 1) == 263.9 and t.spend["outline_plan"].calls == 2
    rows = {r["group"]: r for r in T.group_rows(t)}
    assert rows["outline_plan"]["parallel"] is True and rows["outline_plan"]["share"] is None and rows["outline_plan"]["about"] == T.INSIDE_TOOL
    assert rows["tools"]["parallel"] is False and round(rows["tools"]["share"], 2) == 0.96
    assert sum(r["share"] for r in rows.values() if not r["parallel"]) <= 1.0001  # the shares fill the turn at most once
    assert "in tool" in T.report(t)


def test_the_first_words_are_timed_from_the_turns_start_and_do_not_add_up_the_calls_inside_a_tool():
    # before compose: 2.3 + 1.9 + 0.9 + the tool's 181.8 + 0.9 + 0.7 = 188.5 s, not 188.5 + 395.8
    assert round(T.first_words_at(OUTLINE + [], "t") or -1, 1) == -1  # compose has no first_token_seconds: no time
    log = [{**e, "first_token_seconds": 1.0} if e.get("purpose") == "compose" else e for e in OUTLINE]
    assert round(T.first_words_at(log, "t") or 0, 1) == 189.5
