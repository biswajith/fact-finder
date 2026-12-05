"""A refusal of a chat tool says what was wrong and what to send instead, and never points to a tool the model cannot use. No model is called."""

import pytest
from chatkit import ctx_of, make_ledger, summaries, use
from ledger_kit import cite, fact

from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.guards import check_listed
from fact_extractor.chat.plan import MAX_REPLANS, Step


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


async def test_resolving_a_resolved_conflict_says_who_can_reopen_it(ws):
    ctx = ctx_of(ws, summaries())
    await use(ctx, "resolve_conflict", conflict_id="q:f_q1", option=1)
    with pytest.raises(ToolError, match=r"already resolved \(as: .+\), so nothing was changed.*reopen it on the Conflicts page") as e:
        await use(ctx, "resolve_conflict", conflict_id="q:f_q1", option=0)
    assert "reopen it first" not in str(e.value)


def running(ws, replans):
    ctx = ctx_of(ws, summaries())
    ctx.plan, ctx.replans = [Step("Read")], replans
    return ctx


async def test_a_change_the_plan_does_not_list_asks_to_propose_again_only_while_that_is_allowed(ws):
    with pytest.raises(ToolError, match="call propose_plan again"):
        check_listed(running(ws, 0), "edit_fact", {"fact_id": "f_d1"})
    with pytest.raises(ToolError) as e:
        check_listed(running(ws, MAX_REPLANS), "edit_fact", {"fact_id": "f_d1"})
    assert "propose_plan" not in str(e.value) and "not in the plan, so the customer can ask for it again" in str(e.value)


async def test_proposing_again_once_it_is_used_up_says_to_leave_the_change_not_to_use_update_plan_for_it(ws):
    with pytest.raises(ToolError) as e:
        await use(running(ws, MAX_REPLANS), "propose_plan", steps=["Read", "Answer"], changes=[])
    assert "Do not call propose_plan again" in str(e.value) and "not in the plan, so the customer can ask for it again" in str(e.value)
    with pytest.raises(ToolError, match="no plan is running"):
        await use(ctx_of(ws, summaries()), "propose_plan", steps=["Read", "Answer"], changes=[])


async def test_get_fact_with_nothing_to_read_says_what_to_give(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"give fact_id, or fact_ids \(up to 20\)"):
        await use(ctx, "get_fact")
    with pytest.raises(ToolError, match="^no fact zz$"):
        await use(ctx, "get_fact", fact_id="zz")


async def test_set_value_with_an_unknown_key_says_how_to_read_keys_or_add_one(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"no value has the key proposal\.due; read the keys with get_values, or give new: true"):
        await use(ctx, "set_value", key="proposal.due", value="2026-01-01")
    with pytest.raises(Exception, match=r"key must be thing\.attribute, for example proposal\.due"):
        await use(ctx, "set_value", key="proposal", value="2026-01-01", new=True)
    assert (await use(ctx, "set_value", key="proposal.due", value="2026-01-01", new=True))["new"] == "2026-01-01"


async def test_raise_conflict_refuses_unknown_change_fields_and_a_single_option(ws):
    ctx = ctx_of(ws, summaries())
    two = [{"label": "A"}, {"label": "B", "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"value": "x", "text": "y"}}]}]
    with pytest.raises(Exception, match=r"fields may contain text, category, flags, note; not value"):
        await use(ctx, "raise_conflict", title="t", description="d", fact_ids=["f_d1", "f_d2"], options=two)
    two[1]["changes"][0]["fields"] = {}
    with pytest.raises(Exception, match="an edit change needs fields"):
        await use(ctx, "raise_conflict", title="t", description="d", fact_ids=["f_d1", "f_d2"], options=two)
    with pytest.raises(Exception, match="give at least two options"):
        await use(ctx, "raise_conflict", title="t", description="d", fact_ids=["f_d1", "f_d2"], options=two[:1])


async def test_a_chart_task_the_facts_give_as_a_time_after_says_to_use_after_and_offset(tmp_path):
    facts = [fact("f_s", "D", "Shortlist: 30 days after the proposals are due.", [cite("p1.1", 1, "30 days after")])]
    ctx = ctx_of(make_ledger(tmp_path, facts), summaries())
    with pytest.raises(ToolError, match=r"give it as a time after another task, not a date: give after \(that task's name\), offset and offset_unit"):
        await use(ctx, "chart", kind="gantt", title="t", tasks=[{"task": "Shortlist", "start": "2024-07-10", "fact_ids": ["f_s"]}])
