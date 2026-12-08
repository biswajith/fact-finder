"""The planner hook of the reading job: the Overview is laid out after a bid's first read only, and a failed plan leaves the
standard Overview. Scripted models only (the summaries' model answers the one pick call, and cites every fact otherwise)."""

import pytest
from apikit import client
from apikit_bids import ADDENDUM, make_app, process_bid, ready_bid, upload

BID = "/api/bids/ulster"
PLAN = "/api/bids/ulster/overview"


@pytest.fixture
async def c(tmp_path):
    app = make_app(tmp_path / "runs")
    async with client(app) as c:
        yield c
    await app.state.services.widgets.wait_idle()


async def test_a_first_read_lays_the_overview_out(c):
    await ready_bid(c)
    assert (await c.get(f"{PLAN}/arrangement")).json()["planned"] is False
    job = await process_bid(c, "ulster", votes=1)
    assert job["status"] == "done" and len(job["steps"]) > 0
    got = (await c.get(f"{PLAN}/arrangement")).json()
    assert got["planned"] is True and got["planned_by"] == "assistant" and got["locked"] == ["gates", "submission", "dates"]
    layout = (await c.get(f"{PLAN}/layout")).json()
    assert layout["saved"] is True and {"gates", "submission", "dates"} <= {k for col in layout["columns"] for k in col}


async def test_a_second_read_of_a_bid_already_read_does_not_plan(c):
    await ready_bid(c)
    await process_bid(c, "ulster", votes=1)
    assert (await c.delete(f"{PLAN}/layout")).json()["saved"] is False  # the arrangement goes with the reset: like any other bid
    assert (await c.get(f"{PLAN}/arrangement")).json()["planned"] is False
    await upload(c, "ulster", "ADD1.pdf", ADDENDUM)
    m = (await c.get(BID)).json()
    no = next(d["no"] for d in m["documents"] if d["doc_id"] == "ADD1")
    assert (await c.patch(f"{BID}/documents/{no}", json={"confirmed": True, "playbook": "change-addendum", "issue_number": 1,
                                                       "issue_date": "2026-08-01"})).status_code == 200
    assert (await process_bid(c, "ulster", votes=1))["status"] == "done"
    assert (await c.get(f"{PLAN}/arrangement")).json()["planned"] is False
    assert (await c.get(f"{PLAN}/layout")).json()["saved"] is False


async def test_a_failed_plan_leaves_the_standard_overview_and_the_job_succeeds(c, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("the planner broke")

    monkeypatch.setattr("fact_extractor.api.jobs.plan_overview", broken)
    await ready_bid(c)
    job = await process_bid(c, "ulster", votes=1)
    assert job["status"] == "done" and job["error"] is None
    assert (await c.get(f"{PLAN}/arrangement")).json()["planned"] is False
    assert (await c.get(f"{PLAN}/layout")).json()["saved"] is False
