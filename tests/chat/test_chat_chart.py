"""The chat's chart tool and the [[chart:ID]] line (DECISIONS 9.37). No model is called."""

import pytest
from chatkit import ScriptedChat, call, ctx_of, run_chat, summaries, use
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.charts import stored_chart, stored_charts
from fact_extractor.settings import Settings

FACTS = [
    fact("f_u1", "S", "The service has 1,200 users in 2025", [cite("p1.1", 1, "1,200 users in 2025.")]),
    fact("f_u2", "S", "Users grow to 2.5k in 2026", [cite("p1.2", 1, "Around 2.5k users in 2026.")]),
    fact("f_p1", "D", "Discovery runs from 2026-01-05 to 2026-02-27", [cite("p2.1", 2, "Discovery: 5 January to 27 February 2026.")]),
    fact("f_r1", "D", "Oral presentations are March 9–13, 2026", [cite("p3.1", 3, "Orals: March 9-13, 2026.")]),
    fact("f_r2", "D", "Interviews are the week of Wednesday March 11, 2026", [cite("p3.2", 3, "Interviews: week of March 11, 2026.")]),
    fact("f_p2", "D", "Go-live is 1 June 2026", [cite("p2.2", 2, "Go-live: 1 June 2026.")]),
]


async def test_a_line_chart_keeps_the_values_its_facts_state_and_says_why_it_dropped_the_rest(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="line", title="Users", unit="users", points=[
        {"label": "2025", "value": 1200, "fact_ids": ["f_u1"]},
        {"label": "2026", "value": 2500, "fact_ids": ["f_u2"]},
        {"label": "2027", "value": 4000, "fact_ids": ["f_u2"]},  # a projection no fact states
        {"label": "2024", "value": 900, "fact_ids": ["f_nope"]},
        {"label": "2025", "value": 1200, "fact_ids": ["f_u1"]},
    ])
    cid = got["chart_id"]
    assert got["marker"] == f"[[chart:{cid}]]" and got["drawn"] == 2
    assert got["dropped"] == ["2027 = 4000: 2027, 4000 is not in the facts it cites",
                              "2024 = 900: it cites no fact the bid has", "2025 = 1200: the same point is given twice"]
    stored = stored_chart(ledger.bid.paths, cid)
    assert [(p["label"], p["value"], p["fact_ids"]) for p in stored["points"]] == [("2025", 1200, ["f_u1"]), ("2026", 2500, ["f_u2"])]
    assert stored_charts(ledger.bid.paths) == {cid} and stored["tasks"] == []


async def test_a_gantt_chart_draws_dated_tasks_and_milestones_and_drops_a_date_the_facts_do_not_give(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Plan", tasks=[
        {"task": "Discovery", "start": "2026-01-05", "end": "2026-02-27", "fact_ids": ["f_p1"]},
        {"task": "Go-live", "start": "2026-06-01", "fact_ids": ["f_p2"]},
        {"task": "Build", "start": "2026-03-01", "end": "2026-05-29", "fact_ids": ["f_p1", "f_p2"]},
        {"task": "Backwards", "start": "2026-06-01", "end": "2026-01-05", "fact_ids": ["f_p1", "f_p2"]},
    ])
    stored = stored_chart(ledger.bid.paths, got["chart_id"])
    assert [(t["task"], t["start"], t["end"]) for t in stored["tasks"]] == [
        ("Discovery", "2026-01-05", "2026-02-27"), ("Go-live", "2026-06-01", "")]
    assert got["dropped"] == ["Build 2026-03-01 to 2026-05-29: 2026-03-01, 2026-05-29 is not in the facts it cites",
                              "Backwards 2026-06-01 to 2026-01-05: it ends before it starts"]


async def test_a_chart_with_nothing_backed_is_an_error_and_stores_nothing(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    with pytest.raises(ToolError, match="nothing could be drawn: Total = 3700"):
        await use(ctx_of(ledger, summaries()), "chart", kind="bar", title="Users",
                  points=[{"label": "Total", "value": 3700, "fact_ids": ["f_u1", "f_u2"]}])
    with pytest.raises(ToolError, match="a gantt chart needs tasks"):
        await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Plan", points=[])
    assert stored_charts(ledger.bid.paths) == set()


async def test_a_chart_of_an_unknown_kind_names_the_kinds_there_are(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    with pytest.raises(ToolError, match="line, bar or gantt"):
        await use(ctx_of(ledger, summaries()), "chart", kind="pie", title="Users", points=[])


def test_a_chart_line_is_kept_only_for_a_chart_the_bid_stored():
    text = "Users by year. [[chart:c_0123456789]]\n[[chart:c_9999999999]]"
    assert clean_blocks(text, set(), charts={"c_0123456789"}) == "Users by year.\n[[chart:c_0123456789]]\n"


def test_a_chart_id_that_is_not_one_is_never_read(tmp_path):
    assert stored_chart(make_ledger(tmp_path, FACTS).bid.paths, "../../manifest") is None


SCHEDULE = [
    fact("f_due", "D", "Proposals due: 2024-06-10 14:00 ET.", [cite("p8.1", 8, "Proposals due June 10, 2024")]),
    fact("f_short", "D", "Shortlist notification: estimated 30 days after the preceding event.", [cite("p8.2", 8, "30 days")]),
    fact("f_pres", "D", "Partner presentations: estimated 60 days after the preceding event.", [cite("p8.3", 8, "60 days")]),
    fact("f_award", "D", "Target final award: estimated 3 months after the preceding event.", [cite("p8.4", 8, "3 months")]),
    fact("f_biz", "D", "Contract signature: 10 business days after award.", [cite("p8.5", 8, "10 business days")]),
]


async def test_a_task_given_as_a_time_after_another_is_counted_by_code_and_drawn_as_estimated(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
        {"task": "Proposals due", "start": "2024-06-10", "fact_ids": ["f_due"]},
        {"task": "Shortlist", "after": "Proposals due", "offset": 30, "fact_ids": ["f_short"]},
        {"task": "Presentations", "after": "shortlist", "offset": 60, "offset_unit": "days", "fact_ids": ["f_pres"]},
        {"task": "Award", "after": "Presentations", "offset": 3, "offset_unit": "months", "fact_ids": ["f_award"]},
    ])
    tasks = stored_chart(ledger.bid.paths, got["chart_id"])["tasks"]
    assert [(t["task"], t["start"], t["estimated"], t.get("after"), t.get("offset")) for t in tasks] == [
        ("Proposals due", "2024-06-10", False, None, None), ("Shortlist", "2024-07-10", True, "Proposals due", "30 days"),
        ("Presentations", "2024-09-08", True, "Shortlist", "60 days"), ("Award", "2024-12-08", True, "Presentations", "3 months")]
    assert got["dropped"] == [] and "facts_of_dropped" not in got


async def test_a_counted_task_is_dropped_when_its_offset_or_anchor_is_not_backed(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
        {"task": "Proposals due", "start": "2024-06-10", "fact_ids": ["f_due"]},
        {"task": "Shortlist", "after": "Proposals due", "offset": 45, "fact_ids": ["f_short"]},
        {"task": "Talks", "after": "Kick-off", "offset": 30, "fact_ids": ["f_short"]},
        {"task": "Weeks", "after": "Proposals due", "offset": 30, "offset_unit": "weeks", "fact_ids": ["f_short"]},
        {"task": "Signature", "after": "Proposals due", "offset": 10, "fact_ids": ["f_biz"]},
        {"task": "Both", "start": "2024-06-10", "after": "Proposals due", "offset": 30, "fact_ids": ["f_short"]},
    ])
    assert got["dropped"] == [
        "Shortlist after Proposals due: 45 is not in the facts it cites",
        "Talks after Kick-off: no task 'Kick-off' is drawn before it",
        "Weeks after Proposals due: the facts it cites do not count in weeks",
        "Signature after Proposals due: the facts it cites count business days, which a calendar cannot place",
        "Both after Proposals due: give either its dates or a time after another task, not both"]
    assert got["facts_of_dropped"]["f_short"] == "Shortlist notification: estimated 30 days after the preceding event."


async def test_when_nothing_can_be_drawn_the_error_quotes_what_the_cited_facts_say(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    with pytest.raises(ToolError, match=r"2026-12-02 is not in the facts it cites\. The facts cited say: f_due: Proposals due: 2024-06-10"):
        await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule",
                  tasks=[{"task": "Proposals due", "start": "2026-12-02", "fact_ids": ["f_due"]}])


async def test_a_value_whose_fact_is_in_an_open_conflict_is_drawn_as_disputed(tmp_path):
    conflict = {"id": "q:f_due", "origin": "check", "kind": "source", "title": "t", "description": "d",
                "fact_ids": ["f_due"], "options": [], "status": "open", "resolution": None}
    ledger = make_ledger(tmp_path, SCHEDULE, conflicts=[conflict])
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
        {"task": "Proposals due", "start": "2024-06-10", "fact_ids": ["f_due"]},
        {"task": "Shortlist", "after": "Proposals due", "offset": 30, "fact_ids": ["f_short"]}])
    assert [t["disputed"] for t in stored_chart(ledger.bid.paths, got["chart_id"])["tasks"]] == [True, False]



async def test_a_chart_reaches_the_reply_through_compose_when_the_draft_is_cut(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    chart = call("chart", "c1", kind="bar", title="Users", unit="users", points=[{"label": "2025", "value": 1200, "fact_ids": ["f_u1"]}])
    model = ScriptedChat([chart], ["Zq9 the chart ", "is here."], ["Here it is."])
    events = await run_chat(ledger, summaries(), model, "Chart the users", settings=Settings(compose_effort="low"))
    [cid] = stored_charts(ledger.bid.paths)
    assert [c.effort for c in model.chat_calls] == [None, None, "low"]
    asked = str(model.seen[2])  # compose is sent the tool result with its marker, and none of the cut text
    assert f"[[chart:{cid}]]" in asked and "Zq9" not in asked
    assert events[-1]["message"]["text"] == "Here it is."


async def test_a_start_only_milestone_is_drawn_and_a_task_counted_after_it_too(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
        {"task": "Proposals due", "start": "2024-06-10", "fact_ids": ["f_due"]},
        {"task": "Shortlist", "after": "Proposals due", "offset": 30, "fact_ids": ["f_short"]},
    ])
    tasks = stored_chart(ledger.bid.paths, got["chart_id"])["tasks"]
    assert [(t["task"], t["start"], t["end"]) for t in tasks] == [
        ("Proposals due", "2024-06-10", ""), ("Shortlist", "2024-07-10", "")]
    assert got["dropped"] == []


async def test_an_end_only_task_is_refused_with_why_and_a_task_counted_after_it_fails(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    with pytest.raises(ToolError) as err:
        await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
            {"task": "Proposals due", "end": "2024-06-10", "fact_ids": ["f_due"]},
            {"task": "Shortlist", "after": "Proposals due", "offset": 30, "fact_ids": ["f_short"]},
        ])
    said = str(err.value)
    assert ("Proposals due 2024-06-10: no start date: a milestone or deadline gives its one date as start, with no end"
            in said)
    assert "Shortlist after Proposals due: no task 'Proposals due' is drawn before it" in said


async def test_a_task_with_no_date_and_a_task_with_a_bad_date_get_their_own_reasons(tmp_path):
    ledger = make_ledger(tmp_path, SCHEDULE)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Schedule", tasks=[
        {"task": "Proposals due", "start": "2024-06-10", "fact_ids": ["f_due"]},
        {"task": "Nothing", "fact_ids": ["f_due"]},
        {"task": "Written out", "start": "June 10, 2024", "fact_ids": ["f_due"]},
        {"task": "Written end", "start": "2024-06-10", "end": "June 10, 2024", "fact_ids": ["f_due"]},
    ])
    no_start = "no start date: a milestone or deadline gives its one date as start, with no end"
    assert got["dropped"] == [
        f"Nothing: {no_start}",
        "Written out June 10, 2024: a date is not written YYYY-MM-DD",
        "Written end 2024-06-10 to June 10, 2024: a date is not written YYYY-MM-DD"]


async def test_a_task_over_a_span_a_fact_states_is_kept_and_a_day_inside_it_is_not(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    got = await use(ctx_of(ledger, summaries()), "chart", kind="gantt", title="Plan", tasks=[
        {"task": "Orals", "start": "2026-03-09", "end": "2026-03-13", "fact_ids": ["f_r1"]},
        {"task": "Interviews", "start": "2026-03-11", "end": "2026-03-13", "fact_ids": ["f_r2"]},
        {"task": "Interviews long", "start": "2026-03-11", "end": "2026-03-17", "fact_ids": ["f_r2"]},
        {"task": "Mid-week", "start": "2026-03-11", "fact_ids": ["f_r1"]},
        {"task": "Orals to the 12th", "start": "2026-03-09", "end": "2026-03-12", "fact_ids": ["f_r1"]},
    ])
    stored = stored_chart(ledger.bid.paths, got["chart_id"])
    assert [(t["task"], t["start"], t["end"]) for t in stored["tasks"]] == [
        ("Orals", "2026-03-09", "2026-03-13"), ("Interviews", "2026-03-11", "2026-03-13")]
    assert got["dropped"] == [
        "Interviews long 2026-03-11 to 2026-03-17: 2026-03-17 is not in the facts it cites",
        "Mid-week 2026-03-11: 2026-03-11 is not in the facts it cites",
        "Orals to the 12th 2026-03-09 to 2026-03-12: 2026-03-12 is not in the facts it cites"]
