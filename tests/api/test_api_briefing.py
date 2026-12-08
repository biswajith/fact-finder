"""Since your last visit: every kind of line, the `since` filter, the limit and a bad date. Stored data only, no model."""

from datetime import date, datetime, timedelta, timezone

import pytest
from apikit import client
from briefkit import Hold, StepEvent, app_over, plain_bid, read_bid

from fact_extractor.store import write_json


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


async def briefing(app, since: str | None = "2026-12-01T00:00:00Z") -> list[dict]:
    async with client(app) as c:
        r = await c.get("/api/briefing", params={"since": since} if since else {})
        assert r.status_code == 200
        return r.json()


async def test_a_document_read_after_since_gives_read_moved_and_conflict_lines_that_open_the_right_page(root):
    read_bid(root, conflict=True)
    got = await briefing(app_over(root))
    by_kind = {r["kind"]: r for r in got}
    assert set(by_kind) == {"read", "moved", "conflicts"}
    assert (by_kind["read"]["text"], by_kind["read"]["to"]) == ("Addendum 2 read", "/bids/b1/changes")
    assert (by_kind["moved"]["text"], by_kind["moved"]["to"]) == ("Addendum 2 moved 1 date", "/bids/b1/changes")
    assert (by_kind["conflicts"]["text"], by_kind["conflicts"]["to"]) == ("1 conflict opened", "/bids/b1/conflicts")
    assert {r["bid_id"] for r in got} == {"b1"} and {r["bid_name"] for r in got} == {"b1"}


async def test_since_leaves_out_what_was_read_before_it(root):
    read_bid(root, conflict=True)
    assert await briefing(app_over(root), "2026-12-04T12:00:01Z") == []
    assert len(await briefing(app_over(root), "2026-12-04T12:00:00Z")) == 3  # a time with no zone is UTC; the very second counts


@pytest.mark.parametrize(("days", "listed"), [(2, True), (10, False)])
async def test_since_defaults_to_the_last_seven_days(root, days, listed):
    bid = read_bid(root)
    write_json(bid.layout.result("Addendum doc", "res1").meta, {"created": (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()})
    assert bool(await briefing(app_over(root), None)) is listed


async def test_a_bid_due_within_two_weeks_is_listed_with_how_long(root):
    soon = date.today() + timedelta(days=5)
    read_bid(root, "soon", moved=False, due=soon.isoformat())
    read_bid(root, "later", moved=False, due=(date.today() + timedelta(days=40)).isoformat())
    read_bid(root, "today", moved=False, due=date.today().isoformat())
    got = {r["bid_id"]: r for r in await briefing(app_over(root), "2030-01-01T00:00:00Z") if r["kind"] == "due"}
    assert set(got) == {"soon", "today"}
    assert (got["soon"]["text"], got["soon"]["to"]) == ("Due in 5 days", "/bids/soon")
    assert got["today"]["text"] == "Due today"


async def test_a_bid_being_read_says_how_far(root):
    plain_bid(root, "busy", documents=7)
    app = app_over(root)
    steps = [StepEvent(n, "save", "done") for n in (1, 2, 3)] + [StepEvent(n, "cut", "running") for n in (4, 5, 6, 7)]
    hold = Hold(app.state.services, "busy", steps)
    try:
        got = await briefing(app)
    finally:
        hold.release()
    assert [(r["kind"], r["text"], r["to"]) for r in got] == [("reading", "3 of 7 documents", "/bids/busy")]


async def test_at_most_twelve_lines_newest_first_and_a_bid_with_no_news_gives_none(root):
    for i in range(14):
        read_bid(root, f"b{i}", moved=False, due=(date.today() + timedelta(days=2)).isoformat())
    plain_bid(root, "quiet")
    got = await briefing(app_over(root))
    assert len(got) == 12 and "quiet" not in {r["bid_id"] for r in got}
    assert got[0]["kind"] == "due"  # a line about now comes before one about a document read on the 4th


@pytest.mark.parametrize("bad", ["yesterday", "2026-13-45", "12/01/2026", ""])
async def test_a_bad_date_is_a_400(root, bad):
    async with client(app_over(root)) as c:
        r = await c.get("/api/briefing", params={"since": bad})
    assert r.status_code == 400 and "since" in r.json()["detail"]
