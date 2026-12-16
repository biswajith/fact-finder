"""The Overview in the chat: reading the cards, and hiding, showing, moving and adding them, each a ledger entry. The bid is one
the assistant laid out (Gates, Submission and Key dates always shown); every model is scripted."""

import json

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call, ctx_of, planning, summaries, use
from overviewkit import cols, ledger_of

from fact_extractor.chat import AWAITING, Agent, chat
from fact_extractor.chat import plan as P
from fact_extractor.chat.args import ChangeOverviewArgs
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools import BY_NAME, PLAN_TOOL_SPECS, READ_TOOLS, TOOL_SPECS, TOOLS, parse
from fact_extractor.summaries import planner
from fact_extractor.summaries import layout as L


@pytest.fixture
async def ledger(tmp_path):
    ledger = ledger_of(tmp_path)
    planner.plan_overview(ledger.bid)
    return ledger


@pytest.fixture
def ctx(ledger):
    return ctx_of(ledger, summaries())


def overview_entries(ledger):
    return [e for e in ledger.log() if e["op"] == "overview"]


async def turn(ledger, model, text="Change the Overview.", plan=None):
    agent = Agent(ledger, summaries(), model, plan, None, NO_COMPOSE)
    return [e async for e in chat(agent, text)]


# --- the tools in the lists -----------------------------------------------------------------------------------


def test_the_summary_tools_are_gone_and_the_rest_keep_their_order():
    names = [t.name for t in TOOLS]
    assert not {"get_summary", "facts_not_in_summary", "generate_summary"} & set(names) and names[-5:] == ["get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules"]
    assert names.index("resolve_conflict") + 1 == names.index("summarise")  # nothing after the removed tools moved


def test_the_two_tools_come_last_so_the_cached_prefix_only_grows_at_the_end():
    assert [t.name for t in TOOLS][-8:] == ["ask_customer", "get_overview", "change_overview", "get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules"]
    assert [s["function"]["name"] for s in TOOL_SPECS][-7:] == ["get_overview", "change_overview", "get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules"]
    assert [s["function"]["name"] for s in PLAN_TOOL_SPECS][-9:] == ["get_overview", "change_overview", "get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules", "update_plan", "propose_plan"]
    assert "get_overview" in READ_TOOLS and "change_overview" not in READ_TOOLS
    assert BY_NAME["change_overview"].changes == ("overview", "widgets", "changes") and not BY_NAME["get_overview"].changes


# --- reading ---------------------------------------------------------------------------------------------------


async def test_get_overview_gives_each_card(ctx):
    got = await use(ctx, "get_overview")
    by_key = {c["id"]: c for c in got["cards"]}
    assert set(by_key) == set(L.CARDS) and by_key["scoring"]["kind"] == "system"  # the planner adds no card: it offers suggestions
    assert by_key["gates"] == {"id": "gates", "title": by_key["gates"]["title"], "kind": "system", "prompt": by_key["gates"]["prompt"],
                               "state": "not written", "why_stale": [], "answer": "", "cited": [], "shown": True, "column": "left", "position": by_key["gates"]["position"],
                               "always_shown": True}
    assert not by_key["scoring"]["always_shown"] and "Key dates" in got["note"]
    assert "library" not in got
    await use(ctx, "change_overview", action="hide", card="scoring")
    again = {c["id"]: c for c in (await use(ctx, "get_overview"))["cards"]}
    assert again["scoring"]["shown"] is False and "column" not in again["scoring"]


# --- changing, as a scripted turn --------------------------------------------------------------------------------


async def test_hiding_scoring_is_a_ledger_entry_and_changes_the_layout(ledger):
    model = ScriptedChat([call("change_overview", action="hide", card="scoring")], ["Scoring is hidden."])
    events = await turn(ledger, model, "Hide the scoring card.")
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is True and tool["label"] == "Changed the Overview"
    assert "scoring" in L.read(ledger.bid.paths)["hidden"]
    [entry] = overview_entries(ledger)
    assert entry["source"] == "chat" and entry["fields"]["what"] == "hide" and entry["fields"]["card"] == "scoring"
    result = json.loads(model.seen[1][-1]["content"])
    assert result["ok"] is True and result["changed"].endswith("is hidden.") and "Changes page" in result["note"]
    row = next(r for r in ledger.corrections() if r["id"] == entry["id"])
    assert row["description"] == "Overview: Scoring criteria hidden"


async def test_the_always_shown_cards_cannot_be_hidden_and_the_model_is_told_why(ledger):
    model = ScriptedChat([call("change_overview", action="hide", card="gates")], ["I could not."])
    events = await turn(ledger, model, "Hide gates.")
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is False
    error = json.loads(model.seen[1][-1]["content"])["error"]
    assert "always shown on an Overview the assistant laid out" in error
    assert overview_entries(ledger) == [] and "gates" not in L.read(ledger.bid.paths)["hidden"]


async def test_move_and_show(ctx):
    before = cols(ctx.ledger.bid)
    done = await use(ctx, "change_overview", action="move", card="scoring", position="first")
    assert done["changed"] == "Scoring criteria is moved." and cols(ctx.ledger.bid)[0][0] == "scoring" != before[0][0]
    await use(ctx, "change_overview", action="move", card="buyer", position="after", relative_to="submission")
    await use(ctx, "change_overview", action="hide", card="questions")
    await use(ctx, "change_overview", action="show", card="questions")
    assert "questions" in [k for c in cols(ctx.ledger.bid) for k in c]
    assert [e["fields"]["what"] for e in overview_entries(ctx.ledger)] == ["move", "move", "hide", "show"]
    await use(ctx, "change_overview", action="hide", card="contract")
    with pytest.raises(ToolError, match="is hidden: show it first"):
        await use(ctx, "change_overview", action="move", card="contract", position="first")
    with pytest.raises(ToolError, match="already there"):
        await use(ctx, "change_overview", action="move", card="scoring", position="first")
    with pytest.raises(ToolError, match="unknown card nope"):
        await use(ctx, "change_overview", action="show", card="nope")
    assert len(overview_entries(ctx.ledger)) == 5  # the refused ones wrote nothing (the four above, and the hide of contract)


# --- bad arguments, refused by name -------------------------------------------------------------------------------


@pytest.mark.parametrize("args, message", [
    ({}, "action: required"),
    ({"action": "delete", "card": "scoring"}, "action must be one of add_card, add_point, rewrite_card, edit_card, reset_card, add_outline, hide, show, move"),
    ({"action": "hide"}, "card is required for hide"),
    ({"action": "hide", "card": "scoring", "position": "first"}, "position is not used by hide: send card"),
    ({"action": "show", "card": "scoring", "description": "x"}, "unknown argument description"),
    ({"action": "add_widget"}, "action must be one of add_card, add_point, rewrite_card, edit_card, reset_card, add_outline, hide, show, move"),
    ({"action": "add_from_library", "widget_id": "wg_0123456789"}, "unknown argument widget_id"),
    ({"action": "move", "card": "scoring"}, "position is required for move"),
    ({"action": "move", "card": "scoring", "position": "middle"}, "position must be one of first, last, before, after"),
    ({"action": "move", "card": "scoring", "position": "before"}, "relative_to is required for position before"),
    ({"action": "move", "card": "scoring", "position": "last", "relative_to": "dates"}, "relative_to is only for position before or after"),
    ({"action": "hide", "card": "scoring", "colour": "red"}, "unknown argument colour"),
    ({"action": "add_card"}, "title is required for add_card"),
    ({"action": "add_card", "title": "Risks"}, "prompt is required for add_card"),
    ({"action": "add_card", "title": "Risks", "prompt": "List the risks.", "card": "gates"}, "card is not used by add_card: send title, prompt"),
    ({"action": "add_card", "title": "x" * 81, "prompt": "List the risks."}, "title must be 1 to 80 characters"),
    ({"action": "add_card", "title": "Risks", "prompt": "x" * 4001}, "prompt must be 1 to 4000 characters"),
    ({"action": "rewrite_card"}, "card is required for rewrite_card"),
    ({"action": "edit_card", "prompt": "List the risks."}, "card is required for edit_card"),
    ({"action": "edit_card", "card": "gates"}, "prompt is required for edit_card"),
    ({"action": "edit_card", "card": "gates", "prompt": "x" * 4001}, "prompt must be 1 to 4000 characters"),
    ({"action": "edit_card", "card": "gates", "prompt": "List.", "title": "x"}, "title is not used by edit_card: send card, prompt"),
    ({"action": "reset_card"}, "card is required for reset_card"),
    ({"action": "reset_card", "card": "gates", "prompt": "x"}, "prompt is not used by reset_card: send card"),
    ({"action": "rewrite_card", "card": "gates", "title": "x"}, "title is not used by rewrite_card: send card"),
    ({"action": "add_outline", "card": "outline"}, "card is not used by add_outline: it takes no arguments besides action"),
])
async def test_bad_arguments_are_refused_precisely(ctx, args, message):
    with pytest.raises(ToolError, match=message):
        await use(ctx, "change_overview", **args)
    assert overview_entries(ctx.ledger) == []


def test_the_arguments_parse_for_each_action():
    for args in ({"action": "add_card", "title": "Risks", "prompt": "List the risks."}, {"action": "rewrite_card", "card": "gates"},
                 {"action": "add_outline"}, {"action": "hide", "card": "scoring"},
                 {"action": "move", "card": "dates", "position": "after", "relative_to": "gates"}):
        assert parse(ChangeOverviewArgs, args).action == args["action"]


# --- the plan ---------------------------------------------------------------------------------------------------


def test_an_overview_change_is_no_listed_change_so_only_always_waits():
    assert "overview" not in P.CHANGE_OPS
    assert P.why_ask("risky", []) == "" and P.why_ask("never", []) == "" and P.why_ask("always", []) == "every plan waits"


PLAN = '{"steps": ["Hide the scoring card", "Say so"]}'


async def test_a_plan_with_always_waits_and_changes_nothing_until_yes(ledger):
    plan = planning("always")
    events = await turn(ledger, ScriptedChat([PLAN]), "Hide the scoring card.", plan)
    assert events[-1]["message"]["planning"]["status"] == AWAITING
    assert overview_entries(ledger) == [] and "scoring" not in L.read(ledger.bid.paths)["hidden"]


async def test_a_plan_with_risky_carries_the_overview_change_out_at_once(ledger):
    model = ScriptedChat([PLAN], [call("change_overview", action="hide", card="scoring"), call("update_plan", "call_2", done=[1])],
                         [call("update_plan", "call_3", done=[2])], ["Scoring is hidden."])
    events = await turn(ledger, model, "Hide the scoring card.", planning("risky"))
    assert [e["ok"] for e in events if e["type"] == "tool" and e["name"] == "change_overview"] == [True]
    assert "status" not in events[-1]["message"]["planning"]
    assert [e["fields"]["what"] for e in overview_entries(ledger)] == ["hide"]


async def test_while_planning_the_change_tool_is_refused_and_the_read_one_works(ledger):
    model = ScriptedChat([call("change_overview", action="hide", card="scoring"), call("get_overview", "call_2")], [PLAN],
                         [call("update_plan", done=[1, 2])], ["ok"])
    events = await turn(ledger, model, "Hide the scoring card.", planning("never"))
    first = [e for e in events if e["type"] == "tool"][:2]
    assert [(e["name"], e["ok"]) for e in first] == [("change_overview", False), ("get_overview", True)]
    assert overview_entries(ledger) == []  # refused while planning: nothing was changed
