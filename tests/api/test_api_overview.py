"""The Overview routes of a bid: the timeline of chosen facts, the counts of the tiles, and how the cards are laid out."""

import pytest
from apikit import bid_with_pdf, client, create_app, make_services, settings_for
from apikit_facts import post_award_fact
from ledger_kit import MORE

from fact_extractor.store.fs import write_json
from fact_extractor.summaries import layout as L

BID = "/api/bids/b1"


@pytest.fixture
async def c(app):
    """The client of the shared app."""
    async with client(app) as c:
        yield c


# --- the timeline -------------------------------------------------------------------------------------------------


async def test_timeline_route(c):
    ids = "f_d3,f_s1,nope"
    rows = (await c.get(f"{BID}/timeline", params={"fact_ids": ids})).json()["rows"]
    assert [r["fact_id"] for r in rows] == ["f_d3", "f_s1"]  # an unknown fact is left out
    assert set(rows[0]) == {"fact_id", "date", "label", "time", "text", "stated_label", "page", "replaced",
                            "doc_no", "internal"}
    assert rows[0]["text"] == "Questions due March 1" and rows[0]["page"] == "2"
    await c.delete(f"{BID}/facts/f_d3")
    rows = (await c.get(f"{BID}/timeline", params={"fact_ids": ids})).json()["rows"]
    assert [r["fact_id"] for r in rows] == ["f_s1"]  # a deleted fact is left out


async def test_timeline_orders_by_the_date_in_the_text_and_reads_the_edited_text(c):
    await c.patch(f"{BID}/facts/f_s1", json={"text": "Submit by 2027-03-01"})
    await c.patch(f"{BID}/facts/f_d3", json={"text": "Questions due 2027-02-10 at 09:00"})
    rows = (await c.get(f"{BID}/timeline", params={"fact_ids": "f_s1,f_b1,f_d3"})).json()["rows"]
    assert [r["fact_id"] for r in rows] == ["f_d3", "f_s1", "f_b1"]  # undated last
    assert (rows[0]["date"], rows[0]["time"], rows[2]["date"]) == ("2027-02-10", "09:00", "")


async def test_timeline_names_between_one_and_twelve_distinct_facts(c):
    for ids in ("", " , ", ",,"):
        r = await c.get(f"{BID}/timeline", params={"fact_ids": ids})
        assert r.status_code == 400 and r.json() == {"detail": "fact_ids must name 1 to 12 facts"}
    assert (await c.get(f"{BID}/timeline")).status_code == 400  # fact_ids is required
    many = ",".join(f"f_{i}" for i in range(13))
    assert (await c.get(f"{BID}/timeline", params={"fact_ids": many})).status_code == 400
    twelve = ",".join(f"f_{i}" for i in range(12))
    assert (await c.get(f"{BID}/timeline", params={"fact_ids": twelve})).json() == {"rows": []}
    thirteen_with_a_repeat = ",".join([*(f"f_{i}" for i in range(12)), "f_0"])
    assert (await c.get(f"{BID}/timeline", params={"fact_ids": thirteen_with_a_repeat})).status_code == 200  # a repeat counts once
    rows = (await c.get(f"{BID}/timeline", params={"fact_ids": " f_s1 , f_s1,f_s1"})).json()["rows"]
    assert [r["fact_id"] for r in rows] == ["f_s1"]


# --- the counts ---------------------------------------------------------------------------------------------------


@pytest.fixture
async def rc(tmp_path):
    """A bid of the MORE facts and one after-award fact."""
    bid_with_pdf(tmp_path, [*MORE, post_award_fact()])
    root = tmp_path / "runs"
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as rc:
        yield rc


async def test_overview_counts_and_by_category_per_view(rc):
    r = (await rc.get(f"{BID}/overview")).json()
    assert set(r) == {"counts", "by_category"}
    assert r["counts"] == {"needs_review": 0, "conflicts": 1, "risk": 1, "mandatory": 1, "unclear": 0}
    assert r["by_category"]["D"] == 3
    after = (await rc.get(f"{BID}/overview", params={"view": "After award"})).json()
    assert after["by_category"] == {"O": 1}
    assert after["counts"] == {"needs_review": 0, "conflicts": 0, "risk": 1, "mandatory": 0, "unclear": 0}
    bid = (await rc.get(f"{BID}/overview", params={"view": "Bid"})).json()
    assert bid["by_category"] == r["by_category"]  # the after-award obligation is a risk and states an amount: kept


async def test_overview_errors(c):
    assert (await c.get(f"{BID}/overview", params={"view": "x"})).status_code == 400
    assert (await c.get("/api/bids/nope/overview")).json() == {"detail": "no such bid"}
    assert (await c.get(f"{BID}/overview", params={"view": "After award"})).json()["by_category"] == {}  # no such facts


async def test_overview_uses_corrections(rc):
    await rc.delete(f"{BID}/facts/f_b1")
    await rc.patch(f"{BID}/facts/f_r1", json={"flags": ["unclear"]})
    r = (await rc.get(f"{BID}/overview")).json()
    assert r["counts"]["unclear"] == 1 and "B" not in r["by_category"]  # a deleted fact is not counted


@pytest.mark.parametrize("view", ["Bid", "After award"])
async def test_overview_and_the_fact_list_agree_per_view(rc, view):
    """The Overview's per-category counts and the Facts page's list and CSV describe the same facts."""
    ov = (await rc.get(f"{BID}/overview", params={"view": view})).json()
    lst = (await rc.get(f"{BID}/facts", params={"view": view})).json()
    assert ov["by_category"] == lst["by_category"] and sum(ov["by_category"].values()) == lst["total"]
    csv = (await rc.get(f"{BID}/facts.csv", params={"view": view})).text
    assert len(csv.strip().splitlines()) == lst["total"] + 1


# --- the Overview layout ------------------------------------------------------------------------------------------


async def test_the_overview_layout_starts_as_the_default_then_saves_and_resets(c):
    v = (await c.get(f"{BID}/overview/layout")).json()
    assert v["saved"] is False and v["columns"][0][0] == "dates" and v["hidden"] == [] and len(v["columns"]) == 2
    body = {"columns": [["gates", "dates"], ["buyer"]], "hidden": ["contract"]}
    put = await c.put(f"{BID}/overview/layout", json=body)
    assert put.status_code == 200 and put.json()["saved"] is True and put.json()["hidden"] == ["contract"]
    got = (await c.get(f"{BID}/overview/layout")).json()
    assert got["columns"][0][:2] == ["gates", "dates"] and got["columns"][1][0] == "buyer"
    assert "contract" not in [k for col in got["columns"] for k in col]
    # the cards the page left out go where there is room, so none is lost
    assert sorted(k for col in got["columns"] for k in col) == sorted(set(L.CARDS) - {"contract"})
    assert abs(len(got["columns"][0]) - len(got["columns"][1])) <= 1
    assert (await c.delete(f"{BID}/overview/layout")).json()["saved"] is False
    assert (await c.get(f"{BID}/overview/layout")).json()["saved"] is False


async def test_a_layout_saved_before_the_columns_is_dealt_into_them(c, app):
    paths = app.state.services.layout.bid("b1")
    old = [{"key": "tiles", "width": "full"}, {"key": "buyer", "width": "half"}, {"key": "dates", "width": "full"},
           {"key": "submission", "width": "half"}]
    write_json(paths.overview, {"cards": old, "hidden": ["questions", "tiles"]})
    got = (await c.get(f"{BID}/overview/layout")).json()
    assert got["saved"] is True and got["hidden"] == ["questions"]
    assert got["columns"][0][:2] == ["buyer", "submission"] and got["columns"][1][0] == "dates"
    assert "tiles" not in [k for col in got["columns"] for k in col]
    await c.delete(f"{BID}/overview/layout")


@pytest.mark.parametrize("body", [
    {"columns": [["nope"], []]},
    {"columns": [["buyer"], []], "hidden": ["buyer"]},
    {"columns": [["buyer"], ["buyer"]]},
    {"columns": [["buyer"]]},
    {"columns": [[], []], "extra": 1},
])
async def test_a_bad_overview_layout_is_refused(c, body):
    r = await c.put(f"{BID}/overview/layout", json=body)
    assert r.status_code in (400, 422), r.text
    assert (await c.get(f"{BID}/overview/layout")).json()["saved"] is False
