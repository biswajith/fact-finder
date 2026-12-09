"""The routes of the assistant's arrangement of an Overview, and the layout routes on a bid it laid out. Scripted models only."""

import asyncio
import json

import pytest
from apikit import ScriptedModels, client, create_app, make_services, settings_for
from cardkit import CardChat
from chatkit import NO_COMPOSE
from overviewkit import ledger_of

from fact_extractor.llm import Scripted
from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.summaries import card_results
from fact_extractor.summaries import layout as L

BID = "/api/bids/b1"
OV = f"{BID}/overview"


def _bid(app):
    return Bid(Layout(app.state.services.layout.root), "b1")


@pytest.fixture
def root(tmp_path):
    ledger_of(tmp_path)
    return tmp_path / "runs"


@pytest.fixture
def app(root):
    summaries = ModelHolder(Scripted())
    return create_app(settings_for(root), make_services(root, models=ScriptedModels(Scripted(), holder=summaries), holder=summaries,
                                                        chat=CardChat(), settings=NO_COMPOSE))


@pytest.fixture
async def c(app):
    async with client(app) as c:
        yield c
    await app.state.services.cards.wait_idle()


@pytest.fixture
async def planned(c, app):
    """The Overview laid out and its first batch of cards written and settled (every card cites f_b1, so none is left off)."""
    r = await c.post(f"{OV}/arrange")
    assert r.status_code == 200 and r.json()["planned"] is True, r.text
    await app.state.services.cards.wait_idle()
    return (await c.get(f"{OV}/arrangement")).json()


# --- a bid the assistant did not lay out ------------------------------------------------------------------------------


async def test_a_bid_with_no_sidecar_reads_as_not_planned_and_every_write_is_404(c, root):
    assert (await c.get(f"{OV}/arrangement")).json() == {
        "planned": False, "planned_by": "", "planned_at": "", "role": "", "roles": [], "arranged_by_reader": False, "standard": False,
        "why": [], "left_off": [], "suggestions": [], "locked": []}
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})).status_code == 404
    assert (await c.put(f"{OV}/arrangement/standard", json={"standard": True})).status_code == 404
    assert (await c.post(f"{OV}/arrangement/suggestions/show:scoring", json={"accept": True})).status_code == 404
    assert not (root / "_bids" / "b1" / "overview-plan.json").exists()


async def test_layout_routes_of_a_bid_with_no_sidecar_are_as_before(c, root):
    default = (await c.get(f"{OV}/layout")).json()
    assert default["saved"] is False
    hidden_gates = {"columns": [[k for k in col if k != "gates"] for col in default["columns"]], "hidden": ["gates"]}
    got = await c.put(f"{OV}/layout", json=hidden_gates)
    assert got.status_code == 200 and got.json()["saved"] is True and "gates" in got.json()["hidden"]  # free to hide anything
    assert not (root / "_bids" / "b1" / "overview-plan.json").exists()  # and nothing is arranged
    assert (await c.delete(f"{OV}/layout")).json()["saved"] is False


# --- arrange -----------------------------------------------------------------------------------------------------------


async def test_arrange_lays_the_overview_out_and_the_view_tells_why(c, planned):
    assert planned["planned_by"] == "assistant" and planned["role"] == "bid_manager" and planned["roles"] == ["bid_manager", "bid_writer"]
    assert planned["arranged_by_reader"] is False and planned["standard"] is False
    assert planned["locked"] == ["gates", "submission", "dates"]
    assert len(planned["why"]) == 8 and {w["kind"] for w in planned["why"]} == {"kept"}  # every card cited a fact: none left off
    assert (await c.get(f"{OV}/arrangement")).json() == planned
    assert (await c.get(f"{OV}/layout")).json()["saved"] is True
    again = await c.post(f"{OV}/arrange")  # already laid out: returned as it is, no second plan
    assert again.status_code == 200 and again.json()["planned_at"] == planned["planned_at"]


async def test_arrange_lays_all_eight_cards_out_at_once_and_queues_them(c, app):
    hold = app.state.services.chat.hold = asyncio.Event()  # the cards wait: nothing is written yet
    r = await c.post(f"{OV}/arrange")
    assert r.json()["planned"] is True and r.json()["left_off"] == []
    layout = (await c.get(f"{OV}/layout")).json()
    assert sorted(k for col in layout["columns"] for k in col) == sorted(L.CARDS) and layout["hidden"] == []  # before any card is written
    assert (await c.get(f"{BID}/cards")).json()["busy"] is True
    hold.set()
    await app.state.services.cards.wait_idle()
    assert (await c.get(f"{OV}/arrangement")).json()["left_off"] == []


async def test_a_card_whose_answer_cites_no_fact_is_left_off_after_the_first_batch(c, app):
    app.state.services.chat.answers = {card_results.card_of(_bid(app), "scoring").prompt: "Nothing is stated."}
    await c.post(f"{OV}/arrange")
    await app.state.services.cards.wait_idle()
    got = (await c.get(f"{OV}/arrangement")).json()
    assert got["left_off"] == ["scoring"] and (await c.get(f"{OV}/layout")).json()["hidden"] == ["scoring"]
    assert next(x for x in got["why"] if x["key"] == "scoring")["kind"] == "left_off"


async def test_arrange_is_refused_without_a_key_while_being_read_and_once_arranged_by_hand(root, tmp_path):
    summaries = ModelHolder(Scripted())
    keyless = create_app(settings_for(root), make_services(root, models=ScriptedModels(None, holder=summaries), holder=summaries))
    async with client(keyless) as c:
        r = await c.post(f"{OV}/arrange")
        assert r.status_code == 400 and "not set" in r.json()["detail"]
        assert (await c.get(f"{OV}/arrangement")).json()["planned"] is False


async def test_arrange_after_the_reader_saved_a_layout_is_409(c):
    default = (await c.get(f"{OV}/layout")).json()
    await c.put(f"{OV}/layout", json={"columns": default["columns"], "hidden": []})
    r = await c.post(f"{OV}/arrange")
    assert r.status_code == 409 and "arranged by hand" in r.json()["detail"]
    assert (await c.get(f"{OV}/arrangement")).json()["planned"] is False


async def test_arrange_while_the_bid_is_being_read_is_409(c, app):
    import threading

    release = threading.Event()
    app.state.services.jobs.submit("b1", lambda say: (release.wait(5), None)[1])  # type: ignore[arg-type,return-value]
    try:
        r = await c.post(f"{OV}/arrange")
        assert r.status_code == 409 and r.json()["detail"].endswith("is still being read")
    finally:
        release.set()


# --- the role and the standard Overview -------------------------------------------------------------------------------


async def test_the_role_reorders_the_cards_and_is_refused_once_arranged(c, planned):
    before = (await c.get(f"{OV}/layout")).json()["columns"]
    got = await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})
    assert got.status_code == 200 and got.json()["role"] == "bid_writer"
    after = (await c.get(f"{OV}/layout")).json()["columns"]
    assert after != before and sorted(k for col in after for k in col) == sorted(k for col in before for k in col)  # same cards, another order
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "chef"})).status_code == 400
    left, right = (await c.get(f"{OV}/layout")).json()["columns"]
    assert (await c.put(f"{OV}/layout", json={"columns": [right, left], "hidden": []})).status_code == 200
    assert (await c.get(f"{OV}/arrangement")).json()["arranged_by_reader"] is True
    r = await c.put(f"{OV}/arrangement/role", json={"role": "bid_manager"})
    assert r.status_code == 409 and "arranged by hand" in r.json()["detail"]


async def test_the_standard_overview_and_the_way_back(c, planned):
    planned_layout = (await c.get(f"{OV}/layout")).json()
    std = await c.put(f"{OV}/arrangement/standard", json={"standard": True})
    assert std.json()["standard"] is True and std.json()["locked"] == []
    assert (await c.get(f"{OV}/layout")).json()["columns"] == [list(L.LEFT), list(L.RIGHT)]
    back = await c.put(f"{OV}/arrangement/standard", json={"standard": False})
    assert back.json()["standard"] is False and back.json()["locked"] == ["gates", "submission", "dates"]
    assert (await c.get(f"{OV}/layout")).json() == planned_layout


# --- suggestions -------------------------------------------------------------------------------------------------------


async def test_the_cards_of_the_documents_read_are_offered_before_they_are_added(c, planned):
    got = (await c.get(f"{OV}/arrangement")).json()
    assert [s["id"] for s in got["suggestions"]] == ["add:buyer_told", "add:competitors", "add:changed"]
    assert "buyer_told" not in [x["id"] for x in (await c.get(f"{BID}/cards")).json()["cards"]]  # offered, not added


async def test_accepting_a_suggestion_adds_and_queues_the_card_and_the_ledger_keeps_it_as_the_page(c, app, planned):
    hold = app.state.services.chat.hold = asyncio.Event()
    r = await c.post(f"{OV}/arrangement/suggestions/add:buyer_told", json={"accept": True})
    assert r.status_code == 200 and "add:buyer_told" not in [s["id"] for s in r.json()["suggestions"]]
    assert r.json()["arranged_by_reader"] is False  # accepting does not lock the role
    mine = {x["id"]: x for x in (await c.get(f"{BID}/cards")).json()["cards"]}["buyer_told"]
    assert mine["kind"] == "suggested" and mine["title"] == "What the buyer told us" and mine["state"] in ("queued", "running")
    assert mine["reason"] == "accepted" and "buyer_told" in [k for col in (await c.get(f"{OV}/layout")).json()["columns"] for k in col]
    hold.set()
    await app.state.services.cards.wait_idle()
    assert {x["id"]: x for x in (await c.get(f"{BID}/cards")).json()["cards"]}["buyer_told"]["written_reason"] == "accepted"
    entry = next(e for e in (await c.get(f"{BID}/changes")).json() if e.get("source") == "ui" and "overview" in json.dumps(e))
    assert entry["source"] == "ui"
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})).status_code == 200


async def test_declining_a_suggestion_is_final(c, planned):
    r = await c.post(f"{OV}/arrangement/suggestions/add:buyer_told", json={"accept": False})
    assert r.status_code == 200 and "add:buyer_told" not in [s["id"] for s in r.json()["suggestions"]]
    assert "add:buyer_told" not in [s["id"] for s in (await c.get(f"{OV}/arrangement")).json()["suggestions"]]
    assert (await c.post(f"{OV}/arrangement/suggestions/add:buyer_told", json={"accept": True})).status_code == 404
    assert [e for e in (await c.get(f"{BID}/changes")).json() if "overview" in json.dumps(e)] == []


async def test_an_unknown_suggestion_is_404(c, planned):
    assert (await c.post(f"{OV}/arrangement/suggestions/add:nothing", json={"accept": True})).status_code == 404


# --- the layout routes on a planned bid -----------------------------------------------------------------------------


async def test_a_page_hide_of_an_always_shown_card_is_refused_only_on_a_planned_bid(c, planned):
    layout = (await c.get(f"{OV}/layout")).json()
    cols = [[k for k in col if k != "gates"] for col in layout["columns"]]
    r = await c.put(f"{OV}/layout", json={"columns": cols, "hidden": [*layout["hidden"], "gates"]})
    assert r.status_code == 400 and "Go/no-go gates must stay shown" in r.json()["detail"]
    assert (await c.get(f"{OV}/arrangement")).json()["arranged_by_reader"] is False  # a refusal arranges nothing
    await c.put(f"{OV}/arrangement/standard", json={"standard": True})  # the standard Overview frees them
    assert (await c.put(f"{OV}/layout", json={"columns": cols, "hidden": [*layout["hidden"], "gates"]})).status_code == 200


async def test_a_layout_put_marks_the_planned_bid_arranged(c, planned):
    layout = (await c.get(f"{OV}/layout")).json()
    left, right = layout["columns"]
    assert (await c.put(f"{OV}/layout", json={"columns": [right, left], "hidden": layout["hidden"]})).status_code == 200
    assert (await c.get(f"{OV}/arrangement")).json()["arranged_by_reader"] is True


async def test_a_layout_put_identical_to_the_current_layout_arranges_nothing(c, planned):
    layout = (await c.get(f"{OV}/layout")).json()
    assert (await c.put(f"{OV}/layout", json={"columns": layout["columns"], "hidden": layout["hidden"]})).status_code == 200
    assert (await c.get(f"{OV}/arrangement")).json()["arranged_by_reader"] is False
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})).status_code == 200


async def test_the_way_back_gives_the_role_back_after_the_reader_arranged(c, planned):
    planned_layout = (await c.get(f"{OV}/layout")).json()
    left, right = planned_layout["columns"]
    await c.put(f"{OV}/layout", json={"columns": [right, left], "hidden": planned_layout["hidden"]})
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})).status_code == 409
    await c.put(f"{OV}/arrangement/standard", json={"standard": True})
    back = (await c.put(f"{OV}/arrangement/standard", json={"standard": False})).json()
    assert back["arranged_by_reader"] is False and back["standard"] is False
    assert (await c.get(f"{OV}/layout")).json() == planned_layout  # the reader's order is not kept
    assert (await c.put(f"{OV}/arrangement/role", json={"role": "bid_writer"})).status_code == 200


async def test_reset_takes_the_arrangement_away(c, root, planned):
    assert (root / "_bids" / "b1" / "overview-plan.json").is_file()
    assert (await c.delete(f"{OV}/layout")).json()["saved"] is False
    assert not (root / "_bids" / "b1" / "overview-plan.json").exists()
    assert (await c.get(f"{OV}/arrangement")).json()["planned"] is False
    default = (await c.get(f"{OV}/layout")).json()
    hide = {"columns": [[k for k in col if k != "gates"] for col in default["columns"]], "hidden": ["gates"]}
    assert (await c.put(f"{OV}/layout", json=hide)).status_code == 200  # like any other bid again
