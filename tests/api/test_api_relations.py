"""The relation routes: reject a relation the build found between two documents, ungroup a group. Offline: models are scripted."""

import pytest
from apikit import client
from apikit_bids import ADDENDUM, make_app, process_bid, ready_bid, upload
from ledger_kit import cite, fact, make_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


def grouped_facts():
    rows = [fact(i, "R", t, [cite(f"p1.{n}", 1, t)]) for n, (i, t) in enumerate([("a", "One."), ("b", "Two.")], 1)]
    for g in rows:
        g.update(group_id="g_1", group_kind="list", group_title="Support")
    return [*rows, fact("c", "R", "Three.", [cite("p1.3", 1, "Three.")])]


@pytest.fixture
async def c(root):
    """A bid `b1` of three facts, two of them in the group `g_1`."""
    make_bid(root.parent, grouped_facts(), name="b1")
    app = make_app(root)
    async with client(app) as c:
        c.app = app
        yield c


async def facts(c, bid="b1"):
    got = (await c.get(f"/api/bids/{bid}/facts", params={"limit": 1000})).json()
    return {f["fact_id"]: f for item in got["items"] for f in item["facts"]}


# --- ungroup --------------------------------------------------------------------------------


async def test_ungroup_returns_the_facts_of_the_group(c, root):
    before = await facts(c)
    assert before["a"]["group_id"] == before["b"]["group_id"] == "g_1" and before["c"]["group_id"] == ""
    r = await c.post("/api/bids/b1/groups/g_1/ungroup", json={"reason": "different"})
    assert r.status_code == 200
    out = r.json()
    assert out["ok"] is True and out["group_id"] == "g_1" and out["relation_id"] is None
    assert [f["fact_id"] for f in out["facts"]] == ["a", "b"] and all(not f["group_id"] and not f["group_title"] for f in out["facts"])
    after = await facts(c)
    assert {f["group_id"] for f in after.values()} == {""} and set(after) == {"a", "b", "c"}  # no fact is lost
    [entry] = [e for e in c.app.state.services.ledgers.of(Bid(Layout(root), "b1")).log() if e["op"] == "ungroup"]
    assert entry["reason"] == "different" and entry["fields"]["group_id"] == "g_1" and entry["source"] == "ui"


async def test_ungroup_needs_no_body(c):
    r = await c.post("/api/bids/b1/groups/g_1/ungroup")
    assert r.status_code == 200 and [f["fact_id"] for f in r.json()["facts"]] == ["a", "b"]
    assert (await c.post("/api/bids/b1/groups/g_1/ungroup", json={})).status_code == 409


async def test_a_group_ungrouped_twice_is_a_conflict_and_an_unknown_group_is_404(c):
    assert (await c.post("/api/bids/b1/groups/g_1/ungroup")).status_code == 200
    again = await c.post("/api/bids/b1/groups/g_1/ungroup")
    assert again.status_code == 409 and again.json()["detail"] == "that group is already ungrouped"
    missing = await c.post("/api/bids/b1/groups/g_nope/ungroup")
    assert missing.status_code == 404 and missing.json()["detail"] == "no group g_nope"
    assert (await c.post("/api/bids/b1/groups/g_nope/ungroup", json={"reason": "x"})).status_code == 404


async def test_ungroup_refuses_a_body_it_does_not_know_and_an_unknown_bid(c):
    assert (await c.post("/api/bids/b1/groups/g_1/ungroup", json={"why": "x"})).status_code == 400
    assert (await facts(c))["a"]["group_id"] == "g_1"  # the refused calls changed nothing
    r = await c.post("/api/bids/nope/groups/g_1/ungroup")
    assert r.status_code == 404 and r.json()["detail"] == "no such bid"
    assert (await c.post("/api/bids/UPPER/groups/g_1/ungroup")).status_code == 404


async def test_a_group_of_another_bid_is_not_found_in_this_one(c, root):
    make_bid(root.parent, [fact("z", "R", "Z.", [cite("p1.9", 1, "Z.")])], name="b2")
    assert (await c.post("/api/bids/b2/groups/g_1/ungroup")).status_code == 404
    assert (await facts(c))["a"]["group_id"] == "g_1"


# --- reject a relation ----------------------------------------------------------------------


async def read_with_addendum(c):
    nos = await ready_bid(c)
    assert (await process_bid(c, "ulster"))["status"] == "done"
    assert (await upload(c, "ulster", "ADD1.pdf", ADDENDUM)).status_code == 200
    await c.patch("/api/bids/ulster/documents/4", json={"playbook": "change-addendum", "issue_number": 1, "issue_date": "2026-08-01",
                                                        "confirmed": True})
    assert (await process_bid(c, "ulster"))["status"] == "done"
    return nos


async def test_a_relation_can_be_rejected_and_the_fact_it_replaced_is_current_again(c):
    nos = await read_with_addendum(c)
    before = await facts(c, "ulster")
    old = next(f for f in before.values() if f["doc_no"] == nos["RFP"] and "June 10" in f["text"])
    new = next(f for f in before.values() if f["doc_no"] == 4)
    assert "replaced" in old["flags"] and old["replaced_by"] == new["fact_id"]
    rid = old["relations"][0]["id"]
    r = await c.post(f"/api/bids/ulster/relations/{rid}/reject", json={"reason": "wrong"})
    assert r.status_code == 200
    out = r.json()
    assert out["ok"] is True and out["relation_id"] == rid and out["group_id"] is None
    ids = [f["fact_id"] for f in out["facts"]]
    assert old["fact_id"] in ids  # the facts the relation was on, as they are now
    shown = next(f for f in out["facts"] if f["fact_id"] == old["fact_id"])
    assert "replaced" not in shown["flags"] and not shown["replaced_by"] and all(rel["id"] != rid for rel in shown["relations"])
    now = await facts(c, "ulster")
    assert "replaced" not in now[old["fact_id"]]["flags"] and not now[old["fact_id"]]["replaced_by"]
    assert set(now) == set(before)  # nothing is lost, the relation is only skipped
    row = next(e for e in c.app.state.services.ledgers.of(_bid(c, "ulster")).log() if e["op"] == "reject_relation")
    assert row["reason"] == "wrong" and row["fields"]["relation_id"] == rid and row["source"] == "ui"


def _bid(c, name):
    return Bid(c.app.state.services.layout, name)


async def test_a_fact_declares_what_its_page_reads(c):
    """The relations of a replaced fact, who replaced it and what an edit changed, as the schema declares them."""
    await read_with_addendum(c)
    all_facts = await facts(c, "ulster")
    old = next(f for f in all_facts.values() if "June 10" in f["text"] and f["relations"])
    new = next(f for f in all_facts.values() if f["doc_no"] == 4)
    rel = next(r for r in old["relations"] if r["kind"] == "REPLACES")
    assert set(rel) >= {"id", "kind", "from", "to"} and rel["to"]["fact_id"] == old["fact_id"] and rel["from"]["fact_id"] == new["fact_id"]
    assert set(rel["from"]) == {"doc_id", "unit", "fact_id"} and old["replaced_by"] == new["fact_id"]
    assert isinstance(old["votes"], list) and isinstance(old["agreement"], str)
    r = await c.patch(f"/api/bids/ulster/facts/{new['fact_id']}", json={"text": "Changed."})
    assert r.status_code == 200
    assert r.json()["original"] == {"text": new["text"]}  # only what the edit changed
    assert (await c.get(f"/api/bids/ulster/facts/{old['fact_id']}")).json()["original"] is None


async def test_a_rejected_relation_is_no_longer_on_the_facts_so_it_is_404(c):
    await read_with_addendum(c)
    old = next(f for f in (await facts(c, "ulster")).values() if "June 10" in f["text"] and f["relations"])
    rid = old["relations"][0]["id"]
    assert (await c.post(f"/api/bids/ulster/relations/{rid}/reject")).status_code == 200  # no body: no reason
    again = await c.post(f"/api/bids/ulster/relations/{rid}/reject")
    assert again.status_code == 404 and again.json()["detail"] == f"no relation {rid}"


async def test_an_unknown_relation_and_an_unknown_bid_are_404(c):
    r = await c.post("/api/bids/b1/relations/r_nope/reject")
    assert r.status_code == 404 and r.json()["detail"] == "no relation r_nope"
    assert (await c.post("/api/bids/b1/relations/r_nope/reject", json={"reason": "x"})).status_code == 404
    r = await c.post("/api/bids/nope/relations/r_nope/reject")
    assert r.status_code == 404 and r.json()["detail"] == "no such bid"
    assert (await c.post("/api/bids/b1/relations/r_nope/reject", json={"why": "x"})).status_code == 400


async def test_a_relation_of_another_bid_cannot_be_rejected_here(c):
    await read_with_addendum(c)
    rid = next(f for f in (await facts(c, "ulster")).values() if f["relations"])["relations"][0]["id"]
    assert (await c.post(f"/api/bids/b1/relations/{rid}/reject")).status_code == 404
    assert any(f["relations"] for f in (await facts(c, "ulster")).values())  # still there
