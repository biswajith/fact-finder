"""Making a widget the way the chat answers (docs/widget-lookups-plan.md): the request is broken down and looked up with
the chat's read tools, then proposed; a proposal may use only facts a tool returned, and what is kept for any bid may hold
none of this bid's names or figures. The model is scripted."""

from chatkit import ScriptedChat, call, make_ledger, summaries

from fact_extractor.chat.agent import Agent
from fact_extractor.chat.widget_lookup import PROPOSE_SPEC, ROUNDS, bid_specific, check, fact_ids_in, make_widget, proper_names

GOOD = {"title": "Key deadlines", "task": "Every deadline the buyer sets, with its date", "shape": "table",
        "columns": ["Deadline", "Date"], "fact_ids": ["f_d1", "f_d3"], "lookups": ["deadline", "due date"]}


def test_the_facts_a_tool_returned_are_found_at_any_depth():
    got = {"hits": [{"fact_id": "f_1", "same_section": [{"fact_id": "f_2"}]}], "row": {"fact_ids": ["f_3"]}, "fact_id": 7}
    assert fact_ids_in(got) == {"f_1", "f_2", "f_3"}


def test_the_bids_own_names_are_the_ones_it_always_capitalises():
    facts = [{"fact_id": "f_1", "text": "The City of Durham runs Oracle Integration Services for its IT team.",
              "mentions": ["City of Durham", "Oracle", "Integration Services", "IT"]},
             {"fact_id": "f_2", "text": "Durham asks for integration services and support.", "mentions": ["Durham"]}]
    names = proper_names(facts)
    assert {"City of Durham", "Oracle", "Durham"} <= set(names)
    assert "Integration Services" not in names and "IT" not in names  # written in lower case too; too short


def test_what_is_kept_for_any_bid_may_hold_no_figure_or_name_of_this_bid():
    assert bid_specific(["Every deadline the buyer sets", "services and support"], ["Durham"]) == []
    assert bid_specific(["Each asset management duty"], ["Asset Management"]) == []  # as written, the generic words
    found = bid_specific(["Insurance Durham asks for", "limits of $1,000,000"], ["Durham"])
    assert found == ["the figure '1,000,000'", "the name 'Durham'"]


def test_a_proposal_uses_only_facts_it_was_shown_and_stays_generic():
    seen = {"f_d1", "f_d3"}
    assert check(GOOD, seen=seen, names=[])[0]["fact_ids"] == ["f_d1", "f_d3"]
    assert "f_x" in check({**GOOD, "fact_ids": ["f_d1", "f_x"]}, seen=seen, names=[])[1]
    assert "2 to 5 columns" in check({**GOOD, "columns": ["Deadline"]}, seen=seen, names=[])[1]
    assert "the figure" in check({**GOOD, "task": "The deadlines, from March 3"}, seen=seen, names=[])[1]
    assert "task" in check({k: v for k, v in GOOD.items() if k != "task"}, seen=seen, names=[])[1]


async def test_a_widget_is_made_from_lookups_and_sent_back_once_for_a_figure(tmp_path):
    model = ScriptedChat(
        ["Which dates are due?\nWhen are questions due?"],  # the breakdown
        [call("search", query="due")],
        [call("propose_widget", **{**GOOD, "task": "Every deadline, March 3 first"})],  # a figure of this bid: sent back
        [call("propose_widget", cid="call_2", **GOOD)],
    )
    made = await make_widget(Agent(make_ledger(tmp_path), summaries(), model), "a table of every deadline")
    assert made.proposal is not None and made.proposal["task"] == GOOD["task"] and made.proposal["fact_ids"] == ["f_d1", "f_d3"]
    assert {"f_d1", "f_d3"} <= made.seen and len(made.problems) == 1 and "March" not in made.proposal["task"]
    assert made.totals["llm_calls"] == 4
    assert "propose_widget" in model.tools[1] and "edit_fact" not in model.tools[1]  # only the tools that read, and the proposal


async def test_a_change_is_refused_and_the_last_round_only_proposes(tmp_path):
    lookups = [[call("search", cid=f"c{n}", query="due")] for n in range(ROUNDS)]
    model = ScriptedChat(["Due dates"], [call("edit_fact", fact_id="f_d1", text="x")], *lookups[1:], [call("search", query="x")],
                         [call("propose_widget", **GOOD)])
    ledger = make_ledger(tmp_path)
    made = await make_widget(Agent(ledger, summaries(), model), "deadlines")
    assert ledger.state().get("f_d1")["text"] == "Bids due March 3"  # nothing changed
    assert model.tools[ROUNDS + 1] == [PROPOSE_SPEC["function"]["name"]] and made.proposal is not None
