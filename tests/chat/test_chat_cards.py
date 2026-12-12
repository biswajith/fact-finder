"""The Overview's cards in the chat (F8 WP5a): get_overview gives each card's state, why it is stale, a clipped answer and its cited
facts; change_overview adds a card (queued for `asked`), writes one again, and adds the Response outline card, with Undo. The card
runner is a recording stand-in: nothing is written."""

import sys

import pytest
from chatkit import ctx_of, summaries, use
from overviewkit import ledger_of, write

from fact_extractor.chat.card_state import document_marks
from fact_extractor.chat.errors import ToolError
from fact_extractor.outline.stored import store_outline
from fact_extractor.summaries import arrange_ops, card_results, planner
from fact_extractor.summaries.answer_hash import inputs_for


class Queue:
    """What the chat takes from the card runner, recording the cards it is asked to write."""

    def __init__(self):
        self.waiting: dict[str, tuple[str, str]] = {}
        self.asked: list[tuple[list[str], str]] = []

    def status(self, bid, card_id):
        return self.waiting.get(card_id)

    def queue(self, bid, card_ids, reason):
        ids = [i for i in card_ids if i not in self.waiting]
        self.asked.append((ids, reason))
        self.waiting.update({i: ("queued", reason) for i in ids})
        return ids


@pytest.fixture
def ctx(tmp_path):
    ledger = ledger_of(tmp_path)
    planner.plan_overview(ledger.bid)
    c = ctx_of(ledger, summaries())
    c.cards = Queue()
    return c


def by_id(got):
    return {c["id"]: c for c in got["cards"]}


def entries(ledger):
    return [e for e in ledger.log() if e["op"] == "overview"]


def written(bid, card, answer, *cited, facts=None):
    """A stored result that is current (its hash is of the facts as they are) or, with other `facts`, stale."""
    state = {f["fact_id"]: f for f in facts or []}
    inputs = inputs_for(cited, state, documents=document_marks(bid), prompt=card_results.card_of(bid, card).prompt)
    card_results.save_result(bid, card, card_results.CardResult("run_1", "after_read", answer, tuple(cited), inputs, inputs.digest()))


# --- get_overview -----------------------------------------------------------------------------------------------


NEW = "List the gates a bidder must pass, one line each."


async def test_get_overview_gives_each_card_its_kind_state_and_answer(ctx):
    bid, facts = ctx.ledger.bid, ctx.ledger.state().facts
    live = [f for f in facts if f["fact_id"] == "f_1"] or facts[:1]
    cited = live[0]["fact_id"]
    written(bid, "gates", "The gates, all of them. " * 100, cited, facts=live)
    write(bid, "scoring", cited, error="the model failed")
    got = by_id(await use(ctx, "get_overview"))
    gates, scoring, buyer = got["gates"], got["scoring"], got["buyer"]
    assert (gates["kind"], gates["state"], gates["why_stale"], gates["cited"]) == ("system", "done", [], [cited])
    assert gates["answer"].endswith("(clipped)") and len(gates["answer"]) < 700
    assert (scoring["state"], scoring["error"]) == ("failed", "the model failed")
    assert (buyer["state"], buyer["answer"], buyer["cited"]) == ("not written", "", [])


async def test_a_card_whose_facts_changed_is_stale_and_says_why(ctx):
    bid, facts = ctx.ledger.bid, ctx.ledger.state().facts
    cited = facts[0]["fact_id"]
    written(bid, "dates", "Due March 3.", cited, facts=[{**facts[0], "text": "an older wording"}])
    got = by_id(await use(ctx, "get_overview"))["dates"]
    assert got["state"] == "stale" and got["why_stale"] and any(cited in why for why in got["why_stale"])


async def test_a_queued_or_running_card_shows_that_and_what_it_was_queued_for(ctx):
    ctx.cards.waiting["gates"] = ("running", "by_hand")
    got = by_id(await use(ctx, "get_overview"))["gates"]
    assert (got["state"], got["queued_for"]) == ("running", "by_hand")


async def test_the_outline_card_is_offered_until_it_is_added_and_then_mirrors_the_outline(ctx, monkeypatch):
    gathering = sys.modules["fact_extractor.outline.gather"]  # the package's `gather` function hides the module's name
    monkeypatch.setattr(gathering, "gather", lambda *a: None)  # the bid has no units to gather here
    monkeypatch.setattr(gathering, "fingerprint", lambda *a: "now")
    first = await use(ctx, "get_overview")
    assert first["not_on_the_overview"] == [{"id": "outline", "title": "Response outline", "add_with": "add_outline"}]
    store_outline(ctx.ledger.bid.paths, {"created": "2026-12-08T10:00:00+00:00", "parts": [{"key": "S1"}], "built_from": "old"})
    await use(ctx, "change_overview", action="add_outline")
    got = await use(ctx, "get_overview")
    outline = by_id(got)["outline"]
    assert "not_on_the_overview" not in got and (outline["kind"], outline["shown"], outline["answer"]) == ("mirror", True, "")
    assert outline["state"] == "stale" and outline["outline_id"].startswith("o_")  # built_from differs from the bid now


async def test_get_overview_gives_the_prompt_each_card_is_written_from_in_full(ctx):
    bid = ctx.ledger.bid
    shipped = card_results.card_of(bid, "gates").prompt
    assert by_id(await use(ctx, "get_overview"))["gates"]["prompt"] == shipped and len(shipped) > 0
    await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    assert by_id(await use(ctx, "get_overview"))["gates"]["prompt"] == NEW  # the bid's edited wording, not the shipped one
    long = "Answer this in detail. " * 100
    added = (await use(ctx, "change_overview", action="add_card", title="Price risks", prompt=long))["card_id"]
    assert by_id(await use(ctx, "get_overview"))[added]["prompt"] == long.strip()  # not clipped
    await use(ctx, "change_overview", action="reset_card", card="gates")
    assert by_id(await use(ctx, "get_overview"))["gates"]["prompt"] == shipped


async def test_the_outline_card_has_no_prompt(ctx, monkeypatch):
    gathering = sys.modules["fact_extractor.outline.gather"]
    monkeypatch.setattr(gathering, "gather", lambda *a: None)
    monkeypatch.setattr(gathering, "fingerprint", lambda *a: "now")
    store_outline(ctx.ledger.bid.paths, {"created": "2026-12-08T10:00:00+00:00", "parts": [{"key": "S1"}], "built_from": "old"})
    await use(ctx, "change_overview", action="add_outline")
    assert "prompt" not in by_id(await use(ctx, "get_overview"))["outline"]


# --- add_card ---------------------------------------------------------------------------------------------------


async def test_add_card_adds_it_shown_queues_it_for_asked_and_is_a_change_with_undo(ctx):
    await use(ctx, "get_overview")
    done = await use(ctx, "change_overview", action="add_card", title="Price risks", prompt="List the risks to our price.")
    card_id = done["card_id"]
    bid = ctx.ledger.bid
    assert card_id.startswith("rc_") and "Price risks is added to the Overview; it is being written" in done["changed"]
    added = card_results.card_of(bid, card_id)
    assert (added.title, added.prompt, added.kind) == ("Price risks", "List the risks to our price.", "chat")
    assert ctx.cards.asked == [([card_id], "asked")]
    assert by_id(await use(ctx, "get_overview"))[card_id]["state"] == "queued"
    [entry] = entries(ctx.ledger)
    assert entry["source"] == "chat" and entry["fields"]["what"] == "add" and entry["fields"]["card"] == card_id
    arrange_ops.undo(bid, entry["fields"])
    assert card_results.card_of(bid, card_id) is None


async def test_add_card_refuses_what_it_cannot_write_and_adds_nothing(ctx):
    await use(ctx, "get_overview")
    for args, message in (({"title": "  ", "prompt": "x"}, "title is required"), ({"title": "t", "prompt": "  "}, "prompt is required")):
        with pytest.raises(ToolError, match=message):
            await use(ctx, "change_overview", action="add_card", **args)
    ctx.cards = None
    with pytest.raises(ToolError, match="card writer is not connected"):
        await use(ctx, "change_overview", action="add_card", title="Risks", prompt="List the risks.")
    assert entries(ctx.ledger) == [] and [c.kind for c in card_results.cards_of(ctx.ledger.bid)].count("chat") == 0


# --- add_point and the read-first rule --------------------------------------------------------------------------


async def point(ctx, card, text):
    return await use(ctx, "change_overview", action="add_point", card=card, point=text)


async def test_add_point_appends_to_the_shipped_prompt_of_a_system_card_and_is_one_ledger_entry_with_undo(ctx):
    bid = ctx.ledger.bid
    shipped = card_results.card_of(bid, "gates").prompt
    await use(ctx, "get_overview")
    done = await point(ctx, "gates", "  the   bid bond ")
    assert card_results.card_of(bid, "gates").prompt == f"{shipped}\n\nAlso cover: the bid bond."
    assert done["changed"] == "Go/no-go gates now also covers: the bid bond; it is being written again." and "Changes page" in done["note"]
    assert ctx.cards.asked == [(["gates"], "asked")]
    [entry] = entries(ctx.ledger)
    assert entry["source"] == "chat" and entry["fields"]["what"] == "edit_prompt"
    assert entry["fields"]["prompt"] == {"before": "", "after": card_results.card_of(bid, "gates").prompt}
    ctx.ledger.undo(entry["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.card_of(bid, "gates").prompt == shipped and card_results.prompt_override(bid, "gates") == ""


async def test_add_point_adds_to_the_prompt_as_it_is_at_the_call_not_as_it_was_read(ctx):
    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    card_results.set_prompt(bid, "gates", NEW)  # a newer wording, after the read
    await point(ctx, "gates", "the bid bond.")
    assert card_results.card_of(bid, "gates").prompt == f"{NEW}\n\nAlso cover: the bid bond."
    [entry] = entries(ctx.ledger)
    assert entry["fields"]["prompt"]["before"] == NEW


async def test_add_point_on_a_chat_added_card_and_a_second_point_keep_the_earlier_ones(ctx):
    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    card = (await use(ctx, "change_overview", action="add_card", title="Risks", prompt="List the risks."))["card_id"]
    ctx.cards.waiting.clear()
    await point(ctx, card, "delivery risks")
    await point(ctx, card, "price risks.")
    assert card_results.card_of(bid, card).prompt == "List the risks.\n\nAlso cover: delivery risks.\n\nAlso cover: price risks."
    last = entries(ctx.ledger)[-1]
    ctx.ledger.undo(last["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.card_of(bid, card).prompt == "List the risks.\n\nAlso cover: delivery risks."


async def test_add_point_keeps_the_form_the_customer_named(ctx):
    await use(ctx, "get_overview")
    await point(ctx, "gates", "the gate dates, as a chart")
    assert card_results.card_of(ctx.ledger.bid, "gates").prompt.endswith("\n\nAlso cover: the gate dates, as a chart.")


async def test_add_point_on_a_hidden_card_adds_it_and_says_show_puts_it_on_the_overview(ctx):
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="hide", card="scoring")
    done = await point(ctx, "scoring", "the bid bond")
    assert "show puts it on the Overview" in done["note"]
    assert by_id(await use(ctx, "get_overview"))["scoring"]["shown"] is False


async def test_add_point_refusals_are_precise_and_change_nothing(ctx):
    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    await point(ctx, "gates", "the bid bond")
    ctx.cards.waiting.clear()
    with pytest.raises(ToolError, match="no card nope; use an id get_overview gives"):
        await point(ctx, "nope", "x")
    with pytest.raises(ToolError, match="drawn from the bid's latest outline and has no question to change"):
        await point(ctx, "outline", "x")
    with pytest.raises(ToolError, match="already has this point: nothing was changed"):
        await point(ctx, "gates", "  THE bid   BOND.")
    card = (await use(ctx, "change_overview", action="add_card", title="Risks", prompt="x" * 3900))["card_id"]
    with pytest.raises(ToolError, match=r"would be 4\d\d\d characters; the most is 4000"):
        await point(ctx, card, "y" * 200)
    for args, message in (({"point": "a\nb"}, "point must be 1 to 300 characters on one line"), ({"point": "z" * 301}, "point must be 1 to 300"),
                          ({}, "point is required"), ({"point": "a", "prompt": "b"}, "prompt is not used by add_point")):
        with pytest.raises(ToolError, match=message):
            await use(ctx, "change_overview", action="add_point", card="gates", **args)
    assert [e["fields"]["what"] for e in entries(ctx.ledger)] == ["edit_prompt", "add"]
    assert card_results.card_of(bid, "gates").prompt.count("Also cover") == 1


async def test_add_point_is_added_when_its_words_are_in_the_prompts_own_wording(ctx):
    """Only earlier added points count as the same point: a point whose words the shipped prompt also uses is a new point."""
    await use(ctx, "get_overview")
    shipped = card_results.card_of(ctx.ledger.bid, "buyer").prompt
    word = next(w for w in shipped.split() if len(w) > 6 and w.isalpha())
    await point(ctx, "buyer", word)
    assert card_results.card_of(ctx.ledger.bid, "buyer").prompt == f"{shipped.rstrip()}\n\nAlso cover: {word}."


async def test_add_card_add_point_and_edit_card_are_refused_until_get_overview_is_read_this_turn(ctx):
    bid = ctx.ledger.bid
    calls = (dict(action="add_card", title="Risks", prompt="List the risks."), dict(action="add_point", card="gates", point="the bid bond"),
             dict(action="edit_card", card="gates", prompt=NEW))
    for args in calls:
        with pytest.raises(ToolError, match="Read the Overview with get_overview first in this turn"):
            await use(ctx, "change_overview", **args)
    assert entries(ctx.ledger) == [] and card_results.prompt_override(bid, "gates") == ""
    await use(ctx, "get_overview")
    for args in calls:
        await use(ctx, "change_overview", **args)
        ctx.cards.waiting.clear()
        await use(ctx, "get_overview")
    assert len(entries(ctx.ledger)) == 3


async def test_the_read_does_not_carry_to_a_new_turn(ctx):
    await use(ctx, "get_overview")
    await point(ctx, "gates", "the bid bond")
    new_turn = ctx_of(ctx.ledger, summaries())  # each turn has its own Ctx
    new_turn.cards = ctx.cards
    with pytest.raises(ToolError, match="Read the Overview with get_overview first in this turn"):
        await point(new_turn, "gates", "another point")


async def test_edit_card_is_refused_when_the_prompt_changed_after_the_read_and_gives_the_current_wording(ctx):
    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    await point(ctx, "gates", "the bid bond")  # changes the prompt after the read
    current = card_results.card_of(bid, "gates").prompt
    with pytest.raises(ToolError, match="changed after get_overview read it") as refused:
        await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    assert repr(current) in str(refused.value)
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    assert card_results.card_of(bid, "gates").prompt == NEW


async def test_edit_card_on_a_card_added_after_the_read_asks_for_a_new_read(ctx):
    await use(ctx, "get_overview")
    card = (await use(ctx, "change_overview", action="add_card", title="Risks", prompt="List the risks."))["card_id"]
    with pytest.raises(ToolError, match="was not in this turn's get_overview"):
        await use(ctx, "change_overview", action="edit_card", card=card, prompt="List the delivery risks.")


# --- rewrite_card -----------------------------------------------------------------------------------------------


async def test_rewrite_card_queues_it_for_asked_and_is_no_ledger_change(ctx):
    done = await use(ctx, "change_overview", action="rewrite_card", card="gates")
    assert ctx.cards.asked == [(["gates"], "asked")] and "Go/no-go gates is being written again" in done["changed"]
    assert entries(ctx.ledger) == []


async def test_rewrite_card_refuses_a_card_already_waiting_an_unknown_one_and_the_outline_card(ctx):
    await use(ctx, "change_overview", action="rewrite_card", card="gates")
    with pytest.raises(ToolError, match="already waiting to be written or being written"):
        await use(ctx, "change_overview", action="rewrite_card", card="gates")
    with pytest.raises(ToolError, match="no card nope; use an id get_overview gives"):
        await use(ctx, "change_overview", action="rewrite_card", card="nope")
    with pytest.raises(ToolError, match="never written; to bring it up to date make the outline again"):
        await use(ctx, "change_overview", action="rewrite_card", card="outline")
    assert ctx.cards.asked == [(["gates"], "asked")]
    ctx.cards = None
    with pytest.raises(ToolError, match="card writer is not connected"):
        await use(ctx, "change_overview", action="rewrite_card", card="buyer")


# --- edit_card and reset_card ------------------------------------------------------------------------------------


async def test_edit_card_changes_a_system_cards_prompt_queues_it_and_is_a_ledger_entry(ctx):
    bid = ctx.ledger.bid
    shipped = card_results.card_of(bid, "gates").prompt
    await use(ctx, "get_overview")
    done = await use(ctx, "change_overview", action="edit_card", card="gates", prompt=f"  {NEW} ")
    assert card_results.card_of(bid, "gates").prompt == NEW and card_results.prompt_override(bid, "gates") == NEW
    assert ctx.cards.asked == [(["gates"], "asked")] and "has the new prompt" in done["changed"] and "Changes page" in done["note"]
    [entry] = entries(ctx.ledger)
    assert entry["source"] == "chat" and entry["fields"]["what"] == "edit_prompt" and entry["fields"]["card"] == "gates"
    assert entry["fields"]["prompt"] == {"before": "", "after": NEW}
    assert next(r for r in ctx.ledger.corrections() if r["id"] == entry["id"])["description"] == "Overview: Go/no-go gates question changed"
    ctx.ledger.undo(entry["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.card_of(bid, "gates").prompt == shipped and card_results.prompt_override(bid, "gates") == ""


async def test_edit_card_on_an_added_card_undoes_to_its_earlier_prompt(ctx):
    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    added = await use(ctx, "change_overview", action="add_card", title="Risks", prompt="List the risks.")
    card = added["card_id"]
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="edit_card", card=card, prompt="List the delivery risks.")
    assert card_results.card_of(bid, card).prompt == "List the delivery risks."
    last = entries(ctx.ledger)[-1]
    assert last["fields"]["prompt"] == {"before": "List the risks.", "after": "List the delivery risks."}
    ctx.ledger.undo(last["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.card_of(bid, card).prompt == "List the risks."


async def test_edit_card_refusals_are_precise_and_write_nothing(ctx):
    await use(ctx, "get_overview")
    shipped = card_results.card_of(ctx.ledger.bid, "gates").prompt
    with pytest.raises(ToolError, match="no card nope; use an id get_overview gives"):
        await use(ctx, "change_overview", action="edit_card", card="nope", prompt=NEW)
    with pytest.raises(ToolError, match="drawn from the bid's latest outline and has no question to change"):
        await use(ctx, "change_overview", action="edit_card", card="outline", prompt=NEW)
    with pytest.raises(ToolError, match="already has this question: nothing was changed"):
        await use(ctx, "change_overview", action="edit_card", card="gates", prompt=shipped)
    ctx.cards = None
    with pytest.raises(ToolError, match="card writer is not connected"):
        await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    assert entries(ctx.ledger) == [] and card_results.prompt_override(ctx.ledger.bid, "gates") == ""


async def test_reset_card_goes_back_to_the_shipped_prompt_and_undo_brings_the_wording_back(ctx):
    bid = ctx.ledger.bid
    shipped = card_results.card_of(bid, "gates").prompt
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    ctx.cards.waiting.clear()
    done = await use(ctx, "change_overview", action="reset_card", card="gates")
    assert card_results.card_of(bid, "gates").prompt == shipped and "shipped prompt" in done["changed"]
    assert ctx.cards.asked[-1] == (["gates"], "asked")
    last = entries(ctx.ledger)[-1]
    assert last["fields"]["what"] == "reset_prompt" and last["fields"]["prompt"] == {"before": NEW, "after": ""}
    assert next(r for r in ctx.ledger.corrections() if r["id"] == last["id"])["description"] == \
        "Overview: Go/no-go gates question reset to the shipped one"
    ctx.ledger.undo(last["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.card_of(bid, "gates").prompt == NEW


async def test_reset_card_refusals_name_the_reason(ctx):
    await use(ctx, "get_overview")
    with pytest.raises(ToolError, match="already runs on its shipped question: there is nothing to reset"):
        await use(ctx, "change_overview", action="reset_card", card="gates")
    added = await use(ctx, "change_overview", action="add_card", title="Risks", prompt="List the risks.")
    with pytest.raises(ToolError, match="only a system card .* has a shipped question to go back to"):
        await use(ctx, "change_overview", action="reset_card", card=added["card_id"])
    with pytest.raises(ToolError, match="no card nope"):
        await use(ctx, "change_overview", action="reset_card", card="nope")
    with pytest.raises(ToolError, match="has no question to change"):
        await use(ctx, "change_overview", action="reset_card", card="outline")
    assert [e["fields"]["what"] for e in entries(ctx.ledger)] == ["add"]


async def test_an_undo_after_the_wording_changed_again_is_a_conflict_and_changes_nothing(ctx):
    from fact_extractor.ledger import Conflict

    bid = ctx.ledger.bid
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="edit_card", card="gates", prompt=NEW)
    first = entries(ctx.ledger)[0]
    await use(ctx, "get_overview")
    await use(ctx, "change_overview", action="edit_card", card="gates", prompt="Another wording.")
    with pytest.raises(Conflict, match="question was changed since"):
        ctx.ledger.undo(first["id"], on_overview=lambda rec: arrange_ops.undo(bid, rec))
    assert card_results.prompt_override(bid, "gates") == "Another wording."
    assert not [e for e in ctx.ledger.log() if e["op"] == "undo"]


# --- add_outline ------------------------------------------------------------------------------------------------


async def test_add_outline_without_an_outline_says_what_to_do_first(ctx):
    with pytest.raises(ToolError, match="no outline yet.*make one first with the outline tool"):
        await use(ctx, "change_overview", action="add_outline")
    assert entries(ctx.ledger) == [] and not card_results.outline_on(ctx.ledger.bid)


async def test_add_outline_puts_the_card_on_the_overview_with_undo_and_refuses_a_second(ctx):
    bid = ctx.ledger.bid
    store_outline(bid.paths, {"created": "2026-12-08T10:00:00+00:00", "parts": [{"key": "S1"}]})
    done = await use(ctx, "change_overview", action="add_outline")
    assert done["card_id"] == "outline" and card_results.outline_on(bid) and ctx.cards.asked == []  # a mirror is never queued
    [entry] = entries(ctx.ledger)
    assert entry["source"] == "chat" and entry["fields"]["card"] == "outline"
    with pytest.raises(ToolError, match="already has the Response outline card"):
        await use(ctx, "change_overview", action="add_outline")
    arrange_ops.undo(bid, entry["fields"])
    assert not card_results.outline_on(bid) and "outline" not in by_id(await use(ctx, "get_overview"))
