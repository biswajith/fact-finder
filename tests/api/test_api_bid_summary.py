"""The Bids list line: open conflicts, state, reading progress, the status line and the pin. Stored data only, no model."""

import pytest
from apikit import client
from briefkit import Hold, StepEvent, app_over, plain_bid, read_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout, write_json


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


async def rows(app) -> dict:
    async with client(app) as c:
        return {r["bid_id"]: r for r in (await c.get("/api/bids")).json()}


async def test_a_bid_never_read_has_no_conflict_count_and_says_so(root):
    plain_bid(root, "empty")
    plain_bid(root, "waiting", documents=2)
    got = await rows(app_over(root))
    assert (got["empty"]["state"], got["empty"]["open_conflicts"], got["empty"]["status_line"]) == ("documents", None, "No documents yet")
    assert (got["waiting"]["status_line"], got["waiting"]["reading"], got["waiting"]["pinned"]) == ("2 documents, not read yet", None, False)


async def test_a_bid_being_read_counts_its_documents_from_the_jobs_steps(root):
    plain_bid(root, "busy", documents=3)
    app = app_over(root)
    steps = [StepEvent(1, "cut", "done"), StepEvent(1, "save", "done"), StepEvent(2, "cut", "running"), StepEvent(3, "cut", "waiting")]
    hold = Hold(app.state.services, "busy", steps)
    try:
        got = (await rows(app))["busy"]
    finally:
        hold.release()
    assert (got["state"], got["reading"], got["status_line"]) == ("reading", {"done": 1, "of": 3}, "Reading 1 of 3 documents")


async def test_a_read_bid_with_a_conflict_says_how_many_are_open(root):
    read_bid(root, conflict=True)
    got = (await rows(app_over(root)))["b1"]
    assert (got["state"], got["open_conflicts"], got["status_line"], got["reading"]) == ("ready", 1, "1 conflict open", None)


async def test_a_read_bid_says_what_the_last_document_moved_else_that_nothing_needs_you(root):
    read_bid(root, "moved")
    read_bid(root, "quiet", moved=False)
    got = await rows(app_over(root))
    assert (got["moved"]["open_conflicts"], got["moved"]["status_line"]) == (0, "1 key date moved by Addendum 2")
    assert (got["quiet"]["open_conflicts"], got["quiet"]["status_line"]) == (0, "Read, nothing needs you")


async def test_pinning_a_bid_is_kept_and_shown_in_the_list(root):
    plain_bid(root, "b")
    async with client(app_over(root)) as c:
        r = await c.patch("/api/bids/b", json={"pinned": True})
        assert r.status_code == 200
        assert (await c.get("/api/bids")).json()[0]["pinned"] is True
        await c.patch("/api/bids/b", json={"pinned": False})
        assert (await c.get("/api/bids")).json()[0]["pinned"] is False


@pytest.mark.parametrize("bad", ["yes", 1, None, [], {}])
async def test_pinned_takes_true_or_false_only(root, bad):
    plain_bid(root, "b")
    async with client(app_over(root)) as c:
        r = await c.patch("/api/bids/b", json={"pinned": bad})
        assert r.status_code in (400, 422)
        assert (await c.get("/api/bids")).json()[0]["pinned"] is False


async def test_a_manifest_written_before_pins_reads_as_not_pinned(root):
    bid = plain_bid(root, "old")
    raw = bid.manifest().to_json()
    del raw["pinned"]
    write_json(bid.paths.manifest, raw)
    assert "pinned" not in Bid(Layout(root), "old").paths.manifest.read_text(encoding="utf-8")
    assert (await rows(app_over(root)))["old"]["pinned"] is False
