"""The Overview in the chat: reading the cards, and hiding, showing, moving and adding them, each a ledger entry. The bid is one
the assistant laid out (Gates, Submission and Key dates always shown); every model is scripted."""

import json

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call, ctx_of, planning, summaries, use
from overviewkit import cols, ledger_of, library_widget
from widgetkit import widget_model

from fact_extractor.chat import AWAITING, Agent, chat
from fact_extractor.chat import plan as P
from fact_extractor.chat.args import ChangeOverviewArgs
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools import BY_NAME, PLAN_TOOL_SPECS, READ_TOOLS, TOOL_SPECS, TOOLS, parse
from fact_extractor.llm import Scripted
from fact_extractor.summaries import SummaryService, WidgetService, planner
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W
from overviewkit import sections


@pytest.fixture
async def ledger(tmp_path):
    ledger = ledger_of(tmp_path)
    planner.plan_overview(ledger.bid)
    return ledger


@pytest.fixture
def widgets():
    return WidgetService(widget_model())


@pytest.fixture
async def ctx(ledger, widgets):
    c = ctx_of(ledger, SummaryService(widgets.model))  # the one scripted model answers DEFINE and the writes
    c.widgets = widgets
    yield c
    await widgets.wait_idle()


def overview_entries(ledger):
    return [e for e in ledger.log() if e["op"] == "overview"]


async def turn(ledger, widgets, model, text="Change the Overview.", plan=None):
    agent = Agent(ledger, summaries(), model, plan, None, NO_COMPOSE, widgets=widgets)
    return [e async for e in chat(agent, text)]


# --- the tools in the lists -----------------------------------------------------------------------------------


def test_the_summary_tools_are_gone_and_the_rest_keep_their_order():
    names = [t.name for t in TOOLS]
    assert not {"get_summary", "facts_not_in_summary", "generate_summary"} & set(names) and names[-1] == "get_bid"
    assert names.index("resolve_conflict") + 1 == names.index("summarise")  # nothing after the removed tools moved


def test_the_two_tools_come_last_so_the_cached_prefix_only_grows_at_the_end():
    assert [t.name for t in TOOLS][-4:] == ["ask_customer", "get_overview", "change_overview", "get_bid"]
    assert [s["function"]["name"] for s in TOOL_SPECS][-3:] == ["get_overview", "change_overview", "get_bid"]
    assert [s["function"]["name"] for s in PLAN_TOOL_SPECS][-5:] == ["get_overview", "change_overview", "get_bid", "update_plan", "propose_plan"]
    assert "get_overview" in READ_TOOLS and "change_overview" not in READ_TOOLS
    assert BY_NAME["change_overview"].changes == ("overview", "widgets", "changes") and not BY_NAME["get_overview"].changes


# --- reading ---------------------------------------------------------------------------------------------------


async def test_get_overview_gives_each_card_and_the_library(ctx):
    wid = library_widget(ctx.ledger.bid.layout)
    got = await use(ctx, "get_overview")
    by_key = {c["id"]: c for c in got["cards"]}
    assert set(by_key) == set(L.CARDS) and by_key["scoring"]["kind"] == "system"  # the planner adds no card: it offers suggestions
    assert by_key["gates"] == {"id": "gates", "title": by_key["gates"]["title"], "kind": "system", "state": "not written", "why_stale": [],
                               "answer": "", "cited": [], "shown": True, "column": "left", "position": by_key["gates"]["position"],
                               "always_shown": True}
    assert not by_key["scoring"]["always_shown"] and "Key dates" in got["note"]
    assert got["library"] == [{"widget_id": wid, "title": "Deadlines", "on_overview": False, "facts": 4}]
    await use(ctx, "change_overview", action="hide", card="scoring")
    again = {c["id"]: c for c in (await use(ctx, "get_overview"))["cards"]}
    assert again["scoring"]["shown"] is False and "column" not in again["scoring"]


async def test_cards_say_what_kind_they_are(ctx):
    wid = library_widget(ctx.ledger.bid.layout)
    await use(ctx, "change_overview", action="add_from_library", widget_id=wid)
    await use(ctx, "change_overview", action="add_widget", description="the deadlines")
    cards = (await use(ctx, "get_overview"))["cards"]
    assert sorted(c["kind"] for c in cards if c["id"] not in L.CARDS) == ["widget", "widget"]
    assert next(c for c in (await use(ctx, "get_overview"))["library"])["on_overview"] is True


# --- changing, as a scripted turn --------------------------------------------------------------------------------


async def test_hiding_scoring_is_a_ledger_entry_and_changes_the_layout(ledger, widgets):
    model = ScriptedChat([call("change_overview", action="hide", card="scoring")], ["Scoring is hidden."])
    events = await turn(ledger, widgets, model, "Hide the scoring card.")
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is True and tool["label"] == "Changed the Overview"
    assert "scoring" in L.read(ledger.bid.paths)["hidden"]
    [entry] = overview_entries(ledger)
    assert entry["source"] == "chat" and entry["fields"]["what"] == "hide" and entry["fields"]["card"] == "scoring"
    result = json.loads(model.seen[1][-1]["content"])
    assert result["ok"] is True and result["changed"].endswith("is hidden.") and "Changes page" in result["note"]
    row = next(r for r in ledger.corrections() if r["id"] == entry["id"])
    assert row["description"] == "Overview: Scoring criteria hidden"


async def test_the_always_shown_cards_cannot_be_hidden_and_the_model_is_told_why(ledger, widgets):
    model = ScriptedChat([call("change_overview", action="hide", card="gates")], ["I could not."])
    events = await turn(ledger, widgets, model, "Hide gates.")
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


async def test_a_library_widget_is_added_and_queued_to_be_written(ctx, widgets):
    wid = library_widget(ctx.ledger.bid.layout)
    done = await use(ctx, "change_overview", action="add_from_library", widget_id=wid)
    assert done["widget_id"] == wid and "(4 facts)" in done["changed"] and wid in W.card_ids(ctx.ledger.bid)
    await widgets.wait_idle()
    assert W.read_bid(ctx.ledger.bid)["written"][wid]["writeup_id"]  # the write ran
    [entry] = overview_entries(ctx.ledger)
    assert entry["fields"]["what"] == "add_library" and entry["fields"]["widget_id"] == wid
    with pytest.raises(ToolError, match="already on this Overview"):
        await use(ctx, "change_overview", action="add_from_library", widget_id=wid)
    with pytest.raises(ToolError, match="no library widget wg_0123456789"):
        await use(ctx, "change_overview", action="add_from_library", widget_id="wg_0123456789")


async def test_a_library_widget_that_shows_no_fact_is_refused(ctx):
    wid = library_widget(ctx.ledger.bid.layout, "Nothing", {"words": ["zzzz-no-such-word"]})
    with pytest.raises(ToolError, match="no fact on this bid fits 'Nothing'"):
        await use(ctx, "change_overview", action="add_from_library", widget_id=wid)
    assert wid not in W.card_ids(ctx.ledger.bid) and overview_entries(ctx.ledger) == []


async def test_a_card_is_made_from_a_description(ctx, widgets):
    done = await use(ctx, "change_overview", action="add_widget", description="every deadline, with its date")
    wid = done["widget_id"]
    assert W.WIDGET_ID.match(wid) and "Deadlines is added to the Overview (4 facts)" in done["changed"]
    d = W.find(ctx.ledger.bid, wid)
    assert d["title"] == "Deadlines" and d["made"].startswith("Added by the chat") and wid in [k for c in cols(ctx.ledger.bid) for k in c]
    await widgets.wait_idle()
    assert W.read_bid(ctx.ledger.bid)["written"][wid]["writeup_id"]
    [entry] = overview_entries(ctx.ledger)
    assert entry["fields"]["what"] == "add" and entry["source"] == "chat"


async def test_a_description_that_picks_no_fact_adds_nothing(tmp_path):
    ledger = ledger_of(tmp_path)
    nothing = widget_model(defined={"title": "Pets", "about": "The office pets", "codes": [], "words": ["zzzz-no-such-word"]})
    c = ctx_of(ledger, SummaryService(nothing))
    c.widgets = WidgetService(nothing)
    with pytest.raises(ToolError, match="no fact on this bid fits 'Pets', so nothing was added"):
        await use(c, "change_overview", action="add_widget", description="the office pets")
    assert W.card_ids(ledger.bid) == [] and overview_entries(ledger) == []


async def test_adding_needs_the_widget_service(ledger):
    c = ctx_of(ledger, summaries())
    with pytest.raises(ToolError, match="not connected"):
        await use(c, "change_overview", action="add_widget", description="the deadlines")
    await use(c, "change_overview", action="hide", card="scoring")  # the rest does not need it


# --- bad arguments, refused by name -------------------------------------------------------------------------------


@pytest.mark.parametrize("args, message", [
    ({}, "action: required"),
    ({"action": "delete", "card": "scoring"}, "action must be one of add_card, rewrite_card, add_outline, add_widget, add_from_library, hide, show, move"),
    ({"action": "hide"}, "card is required for hide"),
    ({"action": "hide", "card": "scoring", "position": "first"}, "position is not used by hide: send card"),
    ({"action": "show", "card": "scoring", "description": "x"}, "description is not used by show"),
    ({"action": "add_widget"}, "description is required for add_widget"),
    ({"action": "add_widget", "description": "x", "card": "scoring"}, "card is not used by add_widget: send description"),
    ({"action": "add_widget", "description": "x" * 601}, "description must be 1 to 600 characters"),
    ({"action": "add_from_library"}, "widget_id is required for add_from_library"),
    ({"action": "add_from_library", "widget_id": "deadlines"}, "widget_id must be a library widget ID"),
    ({"action": "add_from_library", "widget_id": "wg_0123456789", "description": "x"}, "description is not used by add_from_library"),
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
    ({"action": "rewrite_card", "card": "gates", "title": "x"}, "title is not used by rewrite_card: send card"),
    ({"action": "add_outline", "card": "outline"}, "card is not used by add_outline: it takes no arguments besides action"),
])
async def test_bad_arguments_are_refused_precisely(ctx, args, message):
    with pytest.raises(ToolError, match=message):
        await use(ctx, "change_overview", **args)
    assert overview_entries(ctx.ledger) == []


def test_the_arguments_parse_for_each_action():
    for args in ({"action": "add_card", "title": "Risks", "prompt": "List the risks."}, {"action": "rewrite_card", "card": "gates"},
                 {"action": "add_outline"}, {"action": "hide", "card": "scoring"}, {"action": "add_widget", "description": "the deadlines"},
                 {"action": "add_from_library", "widget_id": "wg_0123456789"},
                 {"action": "move", "card": "dates", "position": "after", "relative_to": "gates"}):
        assert parse(ChangeOverviewArgs, args).action == args["action"]


# --- the plan ---------------------------------------------------------------------------------------------------


def test_an_overview_change_is_no_listed_change_so_only_always_waits():
    assert "overview" not in P.CHANGE_OPS
    assert P.why_ask("risky", []) == "" and P.why_ask("never", []) == "" and P.why_ask("always", []) == "every plan waits"


PLAN = '{"steps": ["Hide the scoring card", "Say so"]}'


async def test_a_plan_with_always_waits_and_changes_nothing_until_yes(ledger, widgets):
    plan = planning("always")
    events = await turn(ledger, widgets, ScriptedChat([PLAN]), "Hide the scoring card.", plan)
    assert events[-1]["message"]["planning"]["status"] == AWAITING
    assert overview_entries(ledger) == [] and "scoring" not in L.read(ledger.bid.paths)["hidden"]


async def test_a_plan_with_risky_carries_the_overview_change_out_at_once(ledger, widgets):
    model = ScriptedChat([PLAN], [call("change_overview", action="hide", card="scoring"), call("update_plan", "call_2", done=[1])],
                         [call("update_plan", "call_3", done=[2])], ["Scoring is hidden."])
    events = await turn(ledger, widgets, model, "Hide the scoring card.", planning("risky"))
    assert [e["ok"] for e in events if e["type"] == "tool" and e["name"] == "change_overview"] == [True]
    assert "status" not in events[-1]["message"]["planning"]
    assert [e["fields"]["what"] for e in overview_entries(ledger)] == ["hide"]


async def test_while_planning_the_change_tool_is_refused_and_the_read_one_works(ledger, widgets):
    model = ScriptedChat([call("change_overview", action="hide", card="scoring"), call("get_overview", "call_2")], [PLAN],
                         [call("update_plan", done=[1, 2])], ["ok"])
    events = await turn(ledger, widgets, model, "Hide the scoring card.", planning("never"))
    first = [e for e in events if e["type"] == "tool"][:2]
    assert [(e["name"], e["ok"]) for e in first] == [("change_overview", False), ("get_overview", True)]
    assert overview_entries(ledger) == []  # refused while planning: nothing was changed
