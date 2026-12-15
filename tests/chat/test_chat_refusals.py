"""A refusal of a chat tool says what was wrong and what to send instead, and never points to a tool the model cannot use. No model is called."""

import pytest
from chatkit import UNIT, ctx_of, summaries, use, with_unit
from ledger_kit import make_ledger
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
        await use(ctx, "set_value", key="proposal.due", value="2026-01-01", kind="update")
    with pytest.raises(Exception, match=r"key must be thing\.attribute, for example proposal\.due"):
        await use(ctx, "set_value", key="proposal", value="2026-01-01", kind="update", new=True)
    assert (await use(ctx, "set_value", key="proposal.due", value="2026-01-01", kind="update", new=True))["new"] == "2026-01-01"


async def test_raise_conflict_refuses_unknown_change_fields_and_a_single_option(ws):
    ctx = ctx_of(ws, summaries())
    two = [{"label": "A"}, {"label": "B", "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"value": "x", "text": "y"}}]}]
    with pytest.raises(Exception, match=r"options\.1\.changes\.0\.fields: unknown argument value; the arguments are: text, category, flags, note"):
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


# --- an argument the tool does not have, or one that does not fit, is refused with what to send ---------------------------------


async def test_an_unknown_argument_is_refused_by_name_with_the_arguments_there_are(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"^bad arguments: unknown argument querry; the arguments are: query, section, queries, label, "
                                        r"category, flag, status, edited, limit$"):
        await use(ctx, "search", querry="deadline")
    with pytest.raises(ToolError, match=r"edit_fact|unknown argument reasoning; the arguments are: fact_id, text, category, flags"):
        await use(ctx, "edit_fact", fact_id="f_d1", text="x", reasoning="y")


async def test_a_nested_unknown_argument_names_where_it_is_and_what_is_there(ws):
    ctx = ctx_of(ws, summaries())
    bad = [{"label": "A"}, {"label": "B", "colour": "red"}]
    with pytest.raises(ToolError, match=r"options\.1: unknown argument colour; the arguments are: label, text, changes"):
        await use(ctx, "raise_conflict", title="t", description="d", fact_ids=["f_d1", "f_d2"], options=bad)


async def test_a_missing_or_wrong_argument_comes_with_its_description_and_allowed_values(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"fact_id: required; a fact ID such as f_0123456789"):
        await use(ctx, "edit_fact", text="x")
    with pytest.raises(ToolError, match=r"fact_ids: Input should be a valid list; several facts in one call"):
        await use(ctx, "get_fact", fact_ids="f_d1")
    with pytest.raises(ToolError, match=r"flags: Input should be a valid list; one of: mandatory, desirable"):
        await use(ctx, "edit_fact", fact_id="f_d1", flags="mandatory")


# --- search -----------------------------------------------------------------------------------------------


async def test_search_with_nothing_to_look_for_says_what_to_give(ws):
    ctx = ctx_of(ws, summaries())
    for args in ({}, {"query": " "}):
        with pytest.raises(ToolError, match=r"give query \(or queries\), or section, or a filter"):
            await use(ctx, "search", **args)
    assert (await use(ctx, "search", flag="mandatory"))["count"] >= 1


async def test_search_refuses_choices_outside_their_lists_and_both_query_forms(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"category ZZ is not one of: B, C, G, X, D"):
        await use(ctx, "search", query="x", category="ZZ")
    with pytest.raises(ToolError, match=r"flag urgent is not one of: mandatory, desirable"):
        await use(ctx, "search", query="x", flag="urgent")
    with pytest.raises(ToolError, match=r"status done is not one of: valid, needs_review, conflict"):
        await use(ctx, "search", query="x", status="done")
    with pytest.raises(ToolError, match=r"give query or queries, not both"):
        await use(ctx, "search", query="x", queries=["y"])


async def test_search_by_a_section_no_heading_has_says_so(ws):
    ctx = ctx_of(ws, summaries())
    got = await use(ctx, "search", section="no such heading")
    assert got["count"] == 0 and 'No section heading contains "no such heading"' in got["note"]
    assert "No section heading" not in (await use(ctx, "search", section="Schedule")).get("note", "")


# --- the other reads --------------------------------------------------------------------------------------


async def test_list_conflicts_get_matrix_and_get_fact_refuse_what_they_do_not_have(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"status closed is not one of: open, resolved"):
        await use(ctx, "list_conflicts", status="closed")
    with pytest.raises(ToolError, match=r"show everything is not one of: matrix, unchecked, outside, unplaced, excluded"):
        await use(ctx, "get_matrix", show="everything")
    with pytest.raises(ToolError, match=r"give fact_id or fact_ids, not both"):
        await use(ctx, "get_fact", fact_id="f_d1", fact_ids=["f_d2"])


# --- changes ----------------------------------------------------------------------------------------------


async def test_add_fact_needs_citation_ids_that_exist(ws):
    ctx = ctx_of(with_unit(ws), summaries())
    for args in ({}, {"citation_ids": []}):
        with pytest.raises(ToolError, match=r"give citation_ids: the source unit IDs \(d<no>:<unit>\) of the fact it relates to"):
            await use(ctx, "add_fact", category="R", text="Needs ISO", **args)
    with pytest.raises(ToolError, match=r"no source unit d9:p1\.1, p7\.7; cite units as d<no>:<unit ID>"):
        await use(ctx, "add_fact", category="R", text="Needs ISO", citation_ids=[UNIT, "d9:p1.1", "p7.7"])
    assert not [e for e in ws.log() if e["op"] == "add"]
    assert (await use(ctx, "add_fact", category="R", text="Needs ISO", citation_ids=[UNIT]))["ok"]


async def test_resolve_conflict_refuses_an_option_and_a_text_together(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"give option or text, not both"):
        await use(ctx, "resolve_conflict", conflict_id="q:f_q1", option=0, text="March 4")
    assert [e for e in ws.log() if e["op"] == "resolve"] == []


async def test_resolve_conflict_dismissed_closes_it_as_not_a_real_conflict_with_the_words_as_reason(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"dismissed \(not a real conflict\) takes no option"):
        await use(ctx, "resolve_conflict", conflict_id="q:f_q1", option=0, dismissed=True, text="same thing")
    assert [e for e in ws.log() if e["op"] == "resolve"] == []
    done = await use(ctx, "resolve_conflict", conflict_id="q:f_q1", dismissed=True, text="same thing twice")
    assert done["ok"] and done["resolution"]["dismissed"] is True and done["resolution"]["text"] == "same thing twice"
    [entry] = [e for e in ws.log() if e["op"] == "resolve"]
    assert entry["fields"]["dismissed"] is True and entry["fields"]["option"] is None and not [e for e in ws.log() if e["op"] == "edit"]


async def test_restore_fact_on_a_fact_never_changed_says_so(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"^nothing to restore: f_d1 was never changed$"):
        await use(ctx, "restore_fact", fact_id="f_d1")
    await use(ctx, "delete_fact", fact_id="f_d1", reason="wrong")
    assert (await use(ctx, "restore_fact", fact_id="f_d1"))["ok"]


async def test_edit_fact_with_nothing_to_change_says_what_to_give(ws):
    ctx = ctx_of(ws, summaries())
    with pytest.raises(ToolError, match=r"nothing to change: give at least one of text, category, flags, note"):
        await use(ctx, "edit_fact", fact_id="f_d1", reason="why")


# --- summarise --------------------------------------------------------------------------------------------


async def test_summarise_refuses_two_ways_to_choose_and_facts_or_documents_it_does_not_have(tmp_path):
    facts = [{**fact("f_a", "D", "Due March 3", [cite("p1.1", 1, "Due March 3")]), "doc_no": 2}]
    ctx = ctx_of(make_ledger(tmp_path, facts), summaries())
    with pytest.raises(ToolError, match=r"give doc_no or fact_ids, not both"):
        await use(ctx, "summarise", about="x", doc_no=2, fact_ids=["f_a"])
    with pytest.raises(ToolError, match=r"no fact f_zz, f_yy; give IDs from search or about"):
        await use(ctx, "summarise", about="x", fact_ids=["f_a", "f_zz", "f_yy"])
    with pytest.raises(ToolError, match=r"no document 5 has facts; the document numbers are: 2"):
        await use(ctx, "summarise", about="x", doc_no=5)


# --- the plan ---------------------------------------------------------------------------------------------


def exploring(ws):
    ctx = ctx_of(ws, summaries())
    ctx.exploring = True
    return ctx


async def test_propose_plan_says_when_it_moved_ids_out_of_a_step_or_cut_the_findings(ws):
    ctx = exploring(ws)
    many = "Read [f_b1], [f_d1], [f_d2], [f_r1], [f_d3] together"
    got = await use(ctx, "propose_plan", steps=[many, "Answer"], findings="x" * 2100, assumed="y " * 300)
    assert "more than 4 fact IDs" in got["note"] and "f_d3" in got["note"] and "at most 4 per step" in got["note"]
    assert "findings were cut to 2000" in got["note"] and "assumption was cut to 400" in got["note"]
    assert "note" not in await use(exploring(ws), "propose_plan", steps=["Read [f_d1]", "Answer"])


async def test_propose_plan_refuses_steps_and_a_question_together(ws):
    with pytest.raises(ToolError, match=r"give steps or question, not both"):
        await use(exploring(ws), "propose_plan", steps=["Read", "Answer"], question="Which deadline?")


async def test_update_plan_with_nothing_to_do_says_what_to_give(ws):
    ctx = running(ws, 0)
    for args in ({}, {"done": [], "revise": []}):
        with pytest.raises(ToolError, match=r"give done \(the numbers of the steps now done\) or revise"):
            await use(ctx, "update_plan", **args)
    assert (await use(ctx, "update_plan", done=[1]))["steps_left"] == []


async def test_several_queries_with_a_big_limit_say_the_cap_and_a_cut_entry_says_what_more_means(ws):
    ctx = ctx_of(ws, summaries())
    big = await use(ctx, "search", queries=["bids", "questions"], limit=50)
    assert "Each query got at most 6 hits, though limit 50 was asked" in big["note"] and "search it alone (query, not queries)" in big["note"]
    assert all(len(r["hits"]) <= 6 for r in big["results"])
    cut = await use(ctx_of(ws, summaries()), "search", queries=["bids", "questions"], limit=1)
    assert any(r.get("more") for r in cut["results"])
    assert cut["note"].startswith("more is how many matches of that query are not shown") and "Each query got" not in cut["note"]
    plain = await use(ctx_of(ws, summaries()), "search", queries=["bids"])
    assert "Each query got" not in plain.get("note", "") and "more is" not in plain.get("note", "")
    alone = await use(ctx_of(ws, summaries()), "search", query="bids", limit=50)
    assert "Each query got" not in alone.get("note", "")


async def test_planning_an_edit_of_a_fact_in_an_open_conflict_says_to_list_the_resolve_and_proposing_again_is_accepted(ws):
    ctx = ctx_of(ws, summaries())
    ctx.plan, ctx.replans = [Step("Read")], 0
    args = dict(steps=["Edit [f_d1]", "Answer"], changes=[{"op": "edit", "id": "f_d1"}])
    with pytest.raises(ToolError) as e:
        await use(ctx, "propose_plan", **args)
    said = str(e.value)
    assert "list {op: resolve, id: q:f_q1} in the plan's changes instead of this change" in said
    assert "call propose_plan again as it is: it will be accepted" in said and "resolve_conflict" not in said
    assert ctx.replans == 0 and ctx.proposed is None
    got = await use(ctx, "propose_plan", **args)
    assert got["ok"] is True and [(c.op, c.id) for c in ctx.proposed.changes] == [("edit", "f_d1")]


async def test_set_value_without_kind_is_refused_naming_the_kinds(ws):
    ctx = ctx_of(ws, summaries())
    before = ws.log()
    with pytest.raises(ToolError, match=r"^bad arguments: kind: required; one of: correction, update, decision$"):
        await use(ctx, "set_value", key="proposal.due", value="2026-01-01", new=True)
    assert ws.log() == before
