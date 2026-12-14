"""The role picked under "Acting as" reaches the model with every message of both chats, as a note of its own. No model is called."""

import pytest
from chatkit import ScriptedChat, run_chat, summaries
from homekit import lookup, two_bids
from ledger_kit import make_ledger

from fact_extractor.chat import Agent
from fact_extractor.chat.actingas import NO_ROLE, acting_as_note
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.chat.home import home_chat
from fact_extractor.chat.turn import chat

ROLE = "VP of Sales"


def test_the_note_names_the_role_and_which_conflicts_are_theirs():
    note = acting_as_note(ROLE)
    assert note.startswith("The user is acting as: VP of Sales. ") and "approver is VP of Sales" in note
    assert "origin policy" in note and note.endswith("No other conflict is assigned to anyone.")


@pytest.mark.parametrize("role", ["", "   "])
def test_with_no_role_the_note_says_none_is_picked_and_how_to_pick(role):
    note = acting_as_note(role)
    assert note == NO_ROLE and "no role under Acting as" in note and "pick a role under Acting as" in note


async def test_the_bid_chat_tells_the_model_the_role_just_before_the_message(tmp_path):
    for role in (ROLE, ""):
        model = ScriptedChat(["Fine."])
        agent = Agent(make_ledger(tmp_path), ModelHolder(summaries()), model, None, None, settings=None)
        _ = [e async for e in chat(agent, "what conflicts am I assigned", acting_as=role)]
        sent = model.seen[0]
        assert sent[-1]["content"] == "what conflicts am I assigned" and sent[-2]["content"] == acting_as_note(role)


async def test_the_bid_chat_without_the_argument_means_no_role(tmp_path):
    model = ScriptedChat(["Fine."])
    await run_chat(make_ledger(tmp_path), summaries(), model, "hi")
    assert model.seen[0][-2]["content"] == NO_ROLE


async def test_the_bid_chat_logs_the_role_with_the_message(tmp_path):
    ledger = make_ledger(tmp_path)
    agent = Agent(ledger, ModelHolder(summaries()), ScriptedChat(["Fine."]), None, None, settings=None)
    _ = [e async for e in chat(agent, "hi", acting_as=ROLE)]
    events = agent.store.events(agent.store.session())
    assert [e["acting_as"] for e in events if e["event"] == "user_message"] == [ROLE]


async def test_the_bids_page_chat_tells_the_model_the_role_with_no_bid_in_context(tmp_path):
    for role in (ROLE, ""):
        model = ScriptedChat(["Fine."])
        h = two_bids(tmp_path / (role or "none"), model)
        _ = [e async for e in home_chat(h.agent, "what do I need to approve", [], acting_as=role)]
        assert model.seen[0][-2]["content"] == acting_as_note(role) and model.seen[0][-1]["content"] == "what do I need to approve"


async def test_the_bids_page_chat_tells_the_model_the_role_in_the_lookups_and_the_combined_answer(tmp_path):
    model = ScriptedChat(*lookup("Due."), ["Done."])
    h = two_bids(tmp_path, model)
    _ = [e async for e in home_chat(h.agent, "what is mine", ["alpha"], acting_as=ROLE)]
    asked = [c for c in model.seen if c[-1]["content"] == "what is mine"]
    assert asked and all(c[-2]["content"] == acting_as_note(ROLE) for c in asked)
    last = model.seen[-1]
    assert last[-2]["content"] == acting_as_note(ROLE) and last[-1]["content"] == "what is mine"
