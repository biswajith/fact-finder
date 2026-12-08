"""Undo of an `overview` entry on the Changes page: the layout is put back, a move that no longer applies is a 409, and the
other kinds of change are undone as before."""

import pytest
from apikit import client
from overviewkit import library_widget

from fact_extractor.bid.manifest import Bid
from fact_extractor.summaries import arrange_ops as ops
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W

BID = "/api/bids/b1"


@pytest.fixture
async def c(app):
    async with client(app) as c:
        yield c
    await app.state.services.summaries.wait_idle()


@pytest.fixture
def bid(app):
    return Bid(app.state.services.layout, "b1")


@pytest.fixture
def ledger(app, bid):
    return app.state.services.ledgers.of(bid)


def columns(bid):
    return L.read(bid.paths, W.card_ids(bid))["columns"]


def hidden(bid):
    return L.read(bid.paths, W.card_ids(bid))["hidden"]


async def feed(c):
    return (await c.get(f"{BID}/changes")).json()


async def test_an_overview_change_is_a_row_with_its_words_and_undo_puts_the_layout_back(c, bid, ledger):
    start = columns(bid)
    ledger.change_overview(ops.hide(bid, "scoring"), source="chat")
    assert "scoring" in hidden(bid)
    [row] = await feed(c)
    assert row["op"] == "overview" and row["source"] == "chat" and row["undone"] is False and row["fact_id"] is None
    assert row["description"] == "Overview: Scoring criteria hidden"
    assert (await c.post(f"{BID}/changes/{row['id']}/undo")).json() == {"ok": True}
    assert hidden(bid) == [] and columns(bid) == start  # back where it was
    [row] = await feed(c)
    assert row["undone"] is True and row["undone_source"] == "ui"
    assert (await c.post(f"{BID}/changes/{row['id']}/undo")).status_code == 409
    assert hidden(bid) == []  # the second undo did not apply it again


async def test_each_kind_is_undone(c, bid, ledger):
    start = columns(bid)
    ledger.change_overview(ops.move(bid, "scoring", "first"), source="ui")
    ledger.change_overview(ops.hide(bid, "questions"), source="chat")
    wid = library_widget(bid.layout)
    ledger.change_overview(ops.add_from_library(bid, wid), source="chat")
    ledger.change_overview(ops.add_widget(bid, W.definition({"title": "Insurance", "about": "Insurance levels", "scope": {"words": ["insur"]}},
                                                              shape="writeup", made="test")), source="chat")
    for row in await feed(c):  # newest first: each is the latest change when it is undone
        assert (await c.post(f"{BID}/changes/{row['id']}/undo")).status_code == 200
    assert columns(bid) == start and hidden(bid) == [] and W.card_ids(bid) == []
    assert all(r["undone"] for r in await feed(c))


async def test_a_move_that_no_longer_applies_is_refused_with_409_and_stays_unundone(c, bid, ledger):
    ledger.change_overview(ops.move(bid, "scoring", "first"), source="chat")
    ops.move(bid, "buyer", "first")  # by hand, afterwards: scoring is no longer where the move put it
    [row] = await feed(c)
    after = columns(bid)
    r = await c.post(f"{BID}/changes/{row['id']}/undo")
    assert r.status_code == 409 and "no longer where that move put it" in r.json()["detail"]
    assert columns(bid) == after and (await feed(c))[0]["undone"] is False


async def test_the_undo_of_other_changes_is_as_before(c, bid, ledger):
    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    ledger.change_overview(ops.hide(bid, "scoring"), source="chat")
    overview, edit = await feed(c)
    assert (edit["op"], overview["op"]) == ("edit", "overview")
    assert (await c.post(f"{BID}/changes/{edit['id']}/undo")).json() == {"ok": True}
    assert "scoring" in hidden(bid)  # undoing the fact edit left the layout alone
    assert (await c.get(f"{BID}/facts/f_b1")).json()["text"] == "Buyer is the County"
    assert (await c.post(f"{BID}/changes/{overview['id']}/undo")).json() == {"ok": True}
    assert hidden(bid) == []
