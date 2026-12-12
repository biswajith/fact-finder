"""A change the chat makes reaches the Overview cards (the services' wiring: the chat tool -> `ModelHolder.notify_change` -> the card runner's
quiet pass -> the staleness hash -> the card queued and written again). Each test runs a chat message through the API with a scripted
model, for a fact read from a document (`f_`) and for one the team added (`u_`). The UI routes' side of the same chain is pinned in
tests/api/test_api_cards.py and test_api_facts.py; the runner's in test_card_runner.py and test_card_new_facts.py. No model is called."""

import asyncio
import dataclasses
import json

import pytest
from apikit import client, create_app, make_services, settings_for
from cardkit import CardChat
from chatkit import NO_COMPOSE, call, with_unit
from ledger_kit import MORE, cite, fact, make_bid
from test_card_new_facts import FakeDecisions

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.llm.scripted import ChatCall
from fact_extractor.store import Layout
from fact_extractor.summaries import card_results as cr

BID = "/api/bids/b1"
DEBOUNCE = 0.3  # long enough to look at the card before it is queued
KEYED = {**fact("f_k1", "D", "Contract term is 3 years", [cite("p6.1", 6, "The term is 3 years.")]), "key": "contract.term", "value": "3 years", "level": 1}
TEAM_FACT = "Late questions are accepted"


class Talk(CardChat):
    """Plays the cards as `CardChat` does, and a chat turn: the tool call `script` gives for the customer's last message, then a closing line."""

    def __init__(self, answers, script):  # type: ignore[no-untyped-def]
        super().__init__(answers)
        self.script = script

    async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def,override]
        said = next((str(m["content"]) for m in reversed(messages) if m["role"] == "user" and m["content"] in self.script), "")
        if not said:
            async for item in super().stream(messages, tools, **kw):
                yield item
            return
        self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), kw.get("cache_key"), kw.get("allow_tools", True), kw.get("effort")))
        asked = [i for i, m in enumerate(messages) if m["role"] == "user" and m["content"] == said][-1]
        yield "Done." if any(m["role"] == "tool" for m in messages[asked:]) else self.script[said]


async def quiet(svc, bid):  # type: ignore[no-untyped-def]
    """Until the debounce has run, then until every card it queued is written."""
    while (st := svc.cards._peek(bid)) is not None and st.timer is not None:
        await asyncio.sleep(0.01)
    await svc.cards.wait_idle()


async def cards(c) -> dict:  # type: ignore[type-arg,no-untyped-def]
    return {x["id"]: x for x in (await c.get(f"{BID}/cards")).json()["cards"]}


async def say(c, text: str) -> None:  # type: ignore[no-untyped-def]
    r = await c.post(f"{BID}/chat", json={"message": text})
    assert r.status_code == 200, r.text
    tools = [e for e in (json.loads(b[len("data: "):]) for b in r.text.split("\n\n") if b) if e["type"] == "tool"]
    assert tools and all(e["ok"] for e in tools), r.text


async def set_up(tmp_path, kind, script, *, decisions=None, facts=None):  # type: ignore[no-untyped-def]
    """A bid whose buyer card is written and cites one fact: `f_d3` (kind "f") or a fact the team added (kind "u").
    Returns the bid, the services, the model, the app, the cited fact's ID."""
    bid = make_bid(tmp_path, facts or MORE)
    root = tmp_path / "runs"
    fid = "f_d3" if kind == "f" else Ledger(Bid(Layout(root), "b1")).add({"text": TEAM_FACT, "category": "D"})["fact_id"]
    if kind == "k":
        fid = "f_k1"
    assert fid.startswith("u_" if kind == "u" else "f_")
    model = Talk({cr.card_of(bid, "buyer").prompt: f"A line about it [{fid}]."}, script(fid))
    svc = make_services(root, chat=model, settings=NO_COMPOSE)
    if decisions is not None:
        svc = dataclasses.replace(svc, decisions=decisions)
    svc.cards.debounce = DEBOUNCE
    return bid, svc, model, create_app(settings_for(root), svc), fid


async def written(c, svc, bid) -> None:  # type: ignore[no-untyped-def]
    await c.post(f"{BID}/cards/write")
    await svc.cards.wait_idle()
    assert svc.cards.stale_cards(bid) == {}


@pytest.mark.parametrize("kind", ["f", "u"])
@pytest.mark.parametrize("tool", ["edit_fact", "delete_fact"])
async def test_a_chat_edit_or_delete_of_a_cited_fact_makes_the_card_stale_and_queues_it(tmp_path, kind, tool):
    args = {"edit_fact": {"text": "Questions are not taken", "values_removed": True}, "delete_fact": {}}[tool]
    bid, svc, model, app, fid = await set_up(tmp_path, kind, lambda fid: {"go": call(tool, "c1", fact_id=fid, reason="customer", **args)})
    async with client(app) as c:
        await written(c, svc, bid)
        before, made = cr.read_result(bid, "buyer"), len(model.written)
        await say(c, "go")
        assert set(svc.cards.stale_cards(bid)) == {"buyer"}  # out of date at once ...
        assert (await cards(c))["buyer"]["state"] == "stale" and svc.cards.status(bid, "buyer") is None  # ... and waiting for the debounce
        await quiet(svc, bid)
        after = cr.read_result(bid, "buyer")
        assert after.reason == "facts_changed" and after.run_id != before.run_id and fid in after.cited  # queued, and written again
        assert len(model.written) == made + 1 and svc.cards.stale_cards(bid) == {}  # the card that cites nothing changed is left alone
        assert (await cards(c))["buyer"]["state"] == "done"


@pytest.mark.parametrize("kind", ["f", "u"])
async def test_a_chat_edit_of_only_the_note_of_a_cited_fact_makes_the_card_stale_and_queues_it(tmp_path, kind):
    bid, svc, model, app, fid = await set_up(tmp_path, kind, lambda fid: {"go": call("edit_fact", "c1", fact_id=fid, note="Ask in week two", reason="customer")})
    async with client(app) as c:
        await written(c, svc, bid)
        before, made = cr.read_result(bid, "buyer"), len(model.written)
        await say(c, "go")
        assert set(svc.cards.stale_cards(bid)) == {"buyer"} and svc.cards.status(bid, "buyer") is None
        assert (await cards(c))["buyer"]["state"] == "stale"
        await quiet(svc, bid)
        after = cr.read_result(bid, "buyer")
        assert after.reason == "facts_changed" and after.run_id != before.run_id and len(model.written) == made + 1
        assert svc.cards.stale_cards(bid) == {} and (await cards(c))["buyer"]["state"] == "done"


@pytest.mark.parametrize("kind", ["f", "u"])
async def test_a_conflict_the_chat_raises_on_a_cited_fact_makes_the_card_stale_and_queues_it(tmp_path, kind):
    def raised(fid):  # type: ignore[no-untyped-def]
        return {"go": call("raise_conflict", "c1", title="Which is right?", description="two readings", fact_ids=[fid],
                           options=[{"label": "Keep it", "text": "as it is"}, {"label": "Drop it", "text": "remove it"}])}
    bid, svc, model, app, fid = await set_up(tmp_path, kind, raised)
    async with client(app) as c:
        await written(c, svc, bid)
        before, made = cr.read_result(bid, "buyer"), len(model.written)
        await say(c, "go")
        assert set(svc.cards.stale_cards(bid)) == {"buyer"} and svc.cards.status(bid, "buyer") is None
        await quiet(svc, bid)
        after = cr.read_result(bid, "buyer")
        assert after.reason == "facts_changed" and after.run_id != before.run_id and len(model.written) == made + 1
        assert svc.cards.stale_cards(bid) == {}  # written with the conflict open: fresh, and it stays so
        [conflict] = [x for x in Ledger(bid).state().conflicts if x["title"] == "Which is right?"]
        assert (await c.post(f"{BID}/conflicts/{conflict['id']}/answer", json={"options": [0]})).status_code == 200
        await quiet(svc, bid)  # settling it is seen too, once: the answer route queues the card at once
        assert svc.cards.stale_cards(bid) == {} and len(model.written) == made + 2
        assert cr.read_result(bid, "buyer").reason == "conflict_answered"


async def test_taking_back_a_conflict_the_chat_raised_makes_the_card_stale_again(tmp_path):
    script = lambda fid: {"go": call("raise_conflict", "c1", title="Which is right?", description="two readings", fact_ids=[fid],  # noqa: E731
                                     options=[{"label": "Keep it", "text": "as it is"}, {"label": "Drop it", "text": "remove it"}])}
    bid, svc, model, app, fid = await set_up(tmp_path, "f", script)
    async with client(app) as c:
        await written(c, svc, bid)
        await say(c, "go")
        await quiet(svc, bid)
        made = len(model.written)
        [raised] = [e for e in Ledger(bid).log() if e["op"] == "raise"]
        assert (await c.post(f"{BID}/changes/{raised['id']}/undo")).status_code == 200
        assert set(svc.cards.stale_cards(bid)) == {"buyer"}
        await quiet(svc, bid)
        assert svc.cards.stale_cards(bid) == {} and len(model.written) == made + 1


async def test_a_chat_value_change_makes_the_card_that_cites_a_fact_stating_the_key_stale_and_queues_it(tmp_path):
    script = lambda fid: {"go": call("set_value", "c1", key="contract.term", value="5 years", kind="update", reason="customer")}  # noqa: E731
    bid, svc, model, app, fid = await set_up(tmp_path, "k", script, facts=[*MORE, KEYED])
    async with client(app) as c:
        await written(c, svc, bid)
        before, made = cr.read_result(bid, "buyer"), len(model.written)
        await say(c, "go")
        assert set(svc.cards.stale_cards(bid)) == {"buyer"} and svc.cards.status(bid, "buyer") is None
        await quiet(svc, bid)
        after = cr.read_result(bid, "buyer")
        assert after.reason == "facts_changed" and after.run_id != before.run_id and len(model.written) == made + 1


@pytest.mark.parametrize("kind", ["f", "u"])
@pytest.mark.parametrize("how", ["restore_fact", "undo"])
async def test_taking_back_a_chat_change_a_card_was_written_after_makes_it_stale_and_queues_it_again(tmp_path, kind, how):
    script = lambda fid: {"go": call("edit_fact", "c1", fact_id=fid, text="Questions are not taken", reason="customer", values_removed=True),  # noqa: E731
                          "back": call("restore_fact", "c2", fact_id=fid)}
    bid, svc, model, app, fid = await set_up(tmp_path, kind, script)
    async with client(app) as c:
        await written(c, svc, bid)
        await say(c, "go")
        await quiet(svc, bid)  # written again with the change
        middle, made = cr.read_result(bid, "buyer"), len(model.written)
        if how == "restore_fact":
            await say(c, "back")
        else:
            [edit] = [e for e in Ledger(bid).log() if e["op"] == "edit"]
            assert (await c.post(f"{BID}/changes/{edit['id']}/undo")).status_code == 200
        assert set(svc.cards.stale_cards(bid)) == {"buyer"} and svc.cards.status(bid, "buyer") is None
        await quiet(svc, bid)
        after = cr.read_result(bid, "buyer")
        assert after.reason == "facts_changed" and after.run_id != middle.run_id and len(model.written) == made + 1
        assert svc.cards.stale_cards(bid) == {}


async def test_a_fact_the_chat_adds_reaches_a_written_card_the_decision_call_says_it_belongs_in(tmp_path):
    script = lambda fid: {"go": call("add_fact", "c1", category="D", text="Proposals are opened in public", citation_ids=["d1:p1.1"])}  # noqa: E731
    decisions = FakeDecisions({"buyer": 0.9, "dates": 0.1})
    bid, svc, model, app, _ = await set_up(tmp_path, "f", script, decisions=decisions)
    with_unit(svc.ledgers.of(bid))
    async with client(app) as c:
        await written(c, svc, bid)
        await say(c, "go")
        assert svc.cards.stale_cards(bid) == {}  # no cited fact changed: only the decision call can bring the new fact in
        await quiet(svc, bid)
        async with asyncio.timeout(10):  # the decision call runs after the debounce timer is gone: wait for the card it queues
            while cr.read_result(bid, "buyer").reason != "facts_added":
                await asyncio.sleep(0.01)
        await svc.cards.wait_idle()
        results = cr.read_all(bid)
        assert results["buyer"].reason == "facts_added" and results["dates"].reason == "by_hand"
        assert len(decisions.requests) == 1
