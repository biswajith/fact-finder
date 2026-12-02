"""The summaries routes of a bid: the sections, generate, the background rebuild, the timeline, and the temporary overview."""

import pytest
from apikit import bid_with_pdf, client, create_app, make_services, settings_for
from apikit_facts import ALL_NO_BID, post_award_fact
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.summaries import (
    BY_KEY,
    SummaryService,
    decisions,
    input_hash,
    section_facts,
    stored,
)

BID = "/api/bids/b1"
KEYS = ["buyer", "submission", "gates", "scoring", "questions", "contract", "requirements", "dates"]


@pytest.fixture
async def c(app):
    """The client of the shared app; a write starts the summaries' rebuild in the background: let it end with the test."""
    async with client(app) as c:
        yield c
    await app.state.services.summaries.wait_idle()


def section(view: dict, key: str) -> dict:
    return [x for x in view["sections"] if x["key"] == key][0]


# --- the sections -------------------------------------------------------------------------------------------------


async def test_summaries_start_empty(c):
    s = (await c.get(f"{BID}/summaries")).json()
    assert set(s) == {"sections", "updating"} and s["updating"] is False and [x["key"] for x in s["sections"]] == KEYS
    assert set(s["sections"][0]) == {"key", "title", "codes", "rows", "source", "generated_at", "stale", "updating",
                                     "fact_count", "uncovered", "error"}
    sub = section(s, "submission")
    assert sub["source"] is None and sub["rows"] == [] and sub["generated_at"] is None and sub["stale"] is False
    assert sub["fact_count"] == 4 and section(s, "gates")["fact_count"] == 0  # the facts that belong to the section


async def test_generate_and_background_rebuild(c, app):
    get = lambda: c.get(f"{BID}/summaries")
    r = await c.post(f"{BID}/summaries/generate", json={"sections": ["submission"]})
    assert r.status_code == 200 and r.json()["updating"] is True
    assert [x["key"] for x in r.json()["sections"]] == KEYS and section(r.json(), "submission")["updating"] is True
    assert section(r.json(), "buyer")["updating"] is False
    await app.state.services.summaries.wait_idle()
    sub = section((await get()).json(), "submission")
    assert sub["source"] == "app" and sub["generated_at"] and not sub["stale"] and len(sub["rows"]) == 6 and not sub["updating"]
    assert set(sub["rows"][0]) == {"row", "text", "page", "fact_ids", "checked", "exhibits"}  # exhibits: DECISIONS 1.17
    assert sub["rows"][0]["exhibits"] == []  # these facts cite no picture and no table
    assert (await get()).json()["updating"] is False
    await c.patch(f"{BID}/facts/f_d1", json={"text": "Bids due March 9"})  # a write starts the rebuild
    await app.state.services.summaries.wait_idle()
    assert not section((await get()).json(), "submission")["stale"]
    assert section((await get()).json(), "contract")["rows"] == []  # never built: not rebuilt by a change
    all_ = await c.post(f"{BID}/summaries/generate", json={})
    assert all_.json()["updating"] is True and all(x["updating"] for x in all_.json()["sections"])
    await app.state.services.summaries.wait_idle()
    assert all(x["generated_at"] for x in (await get()).json()["sections"])


async def test_generate_without_a_body_or_with_no_sections_writes_all(c, app):
    r = await c.post(f"{BID}/summaries/generate")
    assert r.status_code == 200 and all(x["updating"] for x in r.json()["sections"])
    await app.state.services.summaries.wait_idle()
    assert all(x["generated_at"] for x in (await c.get(f"{BID}/summaries")).json()["sections"])
    r = await c.post(f"{BID}/summaries/generate", json={"sections": []})
    assert all(x["updating"] for x in r.json()["sections"])
    r = await c.post(f"{BID}/summaries/generate", json={"sections": None})
    assert r.status_code == 200


async def test_generate_of_a_section_with_no_facts_writes_empty_rows(c, app):
    await c.post(f"{BID}/summaries/generate", json={"sections": ["gates"]})
    await app.state.services.summaries.wait_idle()
    gates = section((await c.get(f"{BID}/summaries")).json(), "gates")
    assert gates["error"] is None and gates["fact_count"] == 0 and gates["source"] == "app"
    assert gates["rows"] and all(r["text"] == "" and r["fact_ids"] == [] for r in gates["rows"])  # the fixed rows, with nothing to say


async def test_generate_errors(c):
    r = await c.post(f"{BID}/summaries/generate", json={"sections": ["nope"]})
    assert r.status_code == 400 and r.json()["detail"].startswith("unknown section nope; sections: buyer, submission")
    assert (await c.post(f"{BID}/summaries/generate", json={"sections": ["submission", "nope"]})).status_code == 400
    assert (await c.post(f"{BID}/summaries/generate", json={"sections": "submission"})).status_code == 400
    assert (await c.post(f"{BID}/summaries/generate", json={"zzz": 1})).status_code == 400
    assert (await c.get(f"{BID}/summaries")).json()["updating"] is False  # a refused request queues nothing
    assert (await c.post(f"{BID}/summaries/pin", json={"fact_ids": ["f_d2"]})).status_code in (404, 405)  # pinning is gone


async def test_a_model_that_fails_is_kept_on_the_section(tmp_path):
    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"

    def broken(system, user):
        raise RuntimeError("the model is down")

    svc = make_services(root, summaries=SummaryService(Scripted(completions=broken)))
    async with client(create_app(settings_for(root), svc)) as c:
        assert (await c.post(f"{BID}/summaries/generate", json={"sections": ["submission"]})).status_code == 200
        await svc.summaries.wait_idle()
        sub = section((await c.get(f"{BID}/summaries")).json(), "submission")
        assert sub["error"] and "the model is down" in sub["error"] and sub["rows"] == [] and not sub["updating"]


async def test_stored_summaries_are_shown_and_stale_when_the_facts_change(tmp_path):
    root = tmp_path / "runs"
    ledger = Ledger(make_bid(tmp_path, MORE, name="sum", runs=root))
    state = ledger.state()
    row = {"row": "Buyer", "text": "The County", "checked": True, "fact_ids": ["f_b1"]}
    facts = section_facts(BY_KEY["buyer"], state.facts)
    stored.write(ledger.bid, {"sections": {"buyer": {"rows": [row], "generated_at": "2026-01-01T00:00:00Z", "error": None,
                                                     "input_hash": input_hash(facts, decisions(state, facts))}}, "pinned": []})
    svc = make_services(root)
    async with client(create_app(settings_for(root), svc)) as c:
        s = section((await c.get("/api/bids/sum/summaries")).json(), "buyer")
        assert s["source"] == "app" and s["rows"][0]["text"] == "The County" and not s["stale"]
        assert s["generated_at"] == "2026-01-01T00:00:00Z" and s["uncovered"] == []
        await c.patch("/api/bids/sum/facts/f_b1", json={"text": "County buys"})  # the hash no longer matches: it is rewritten
        await svc.summaries.wait_idle()
        again = section((await c.get("/api/bids/sum/summaries")).json(), "buyer")
        assert not again["stale"] and again["generated_at"] != "2026-01-01T00:00:00Z"


# --- the timeline --------------------------------------------------------------------------------------------------


async def test_timeline_route(c):
    ids = "f_d3,f_s1,nope"
    rows = (await c.get(f"{BID}/timeline", params={"fact_ids": ids})).json()["rows"]
    assert [r["fact_id"] for r in rows] == ["f_d3", "f_s1"]  # an unknown fact is left out
    assert set(rows[0]) == {"fact_id", "date", "label", "time", "text", "page", "replaced", "doc_no", "internal"}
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


# --- the temporary overview ----------------------------------------------------------------------------------------


@pytest.fixture
async def rc(tmp_path):
    """A bid of the MORE facts and one after-award fact."""
    bid_with_pdf(tmp_path, [*MORE, post_award_fact()])
    root = tmp_path / "runs"
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as rc:
        yield rc
    await app.state.services.summaries.wait_idle()


async def test_overview_shape_counts_and_views(rc):
    r = (await rc.get(f"{BID}/overview")).json()
    assert set(r) == {"overview", "counts", "by_category", "has_post_award", "views"}
    assert r["views"] == ["All", "Bid", "After award"] and r["has_post_award"] is True
    assert r["counts"] == {"needs_review": 0, "conflicts": 1, "risk": 1, "mandatory": 1, "unclear": 0}
    assert r["by_category"]["D"] == 3 and set(r["overview"]) >= {"buyer_facts", "dates", "gates", "scoring"}
    assert not {"summary", "buyer"} & set(r["overview"])
    after = (await rc.get(f"{BID}/overview", params={"view": "After award"})).json()
    assert after["by_category"] == {"O": 1} and after["has_post_award"] is True
    assert after["counts"] == {"needs_review": 0, "conflicts": 0, "risk": 1, "mandatory": 0, "unclear": 0}
    bid = (await rc.get(f"{BID}/overview", params={"view": "Bid"})).json()
    assert bid["by_category"] == r["by_category"]  # the after-award obligation is a risk and states an amount: kept


async def test_overview_errors(rc):
    assert (await rc.get(f"{BID}/overview", params={"view": "x"})).status_code == 400
    assert (await rc.get("/api/bids/nope/overview")).json() == {"detail": "no such bid"}


async def test_overview_uses_corrections(rc):
    await rc.delete(f"{BID}/facts/f_b1")
    await rc.patch(f"{BID}/facts/f_r1", json={"flags": ["unclear"]})
    r = (await rc.get(f"{BID}/overview")).json()
    assert r["counts"]["unclear"] == 1 and "B" not in r["by_category"]  # a deleted fact is not counted
    assert r["overview"]["unclear"][0]["text"] == "Vendor must keep 24/7 support"
    assert r["overview"]["buyer_facts"] == []


async def test_overview_without_after_award_facts(c):
    r = (await c.get(f"{BID}/overview")).json()
    assert r["has_post_award"] is False
    assert (await c.get(f"{BID}/overview", params={"view": "After award"})).json()["by_category"] == {}


@pytest.mark.parametrize("view", ["Bid", "After award"])
async def test_overview_and_the_fact_list_agree_per_view(rc, view):
    """The Overview's per-category counts and the Facts page's list and CSV describe the same facts."""
    ov = (await rc.get(f"{BID}/overview", params={"view": view})).json()
    lst = (await rc.get(f"{BID}/facts", params={"view": view})).json()
    assert ov["by_category"] == lst["by_category"] and sum(ov["by_category"].values()) == lst["total"]
    csv = (await rc.get(f"{BID}/facts.csv", params={"view": view})).text
    assert len(csv.strip().splitlines()) == lst["total"] + 1


@pytest.mark.parametrize("bid", ALL_NO_BID)
async def test_every_summaries_route_of_a_bid_that_does_not_exist_is_404(c, bid):
    p = f"/api/bids/{bid}"
    calls = [("GET", "/summaries", {}), ("POST", "/summaries/generate", {"json": {}}), ("GET", "/timeline?fact_ids=f_b1", {}),
             ("GET", "/overview", {})]
    for method, path, kw in calls:
        r = await c.request(method, p + path, **kw)
        ok = (404, 405) if "%2F" in bid.upper() and method != "GET" else (404,)  # a slash in the id: no route, the frontend's catch-all
        assert r.status_code in ok and "detail" in r.json(), (method, path, bid, r.text)


# --- the Overview layout ------------------------------------------------------------------------------------------


async def test_the_overview_layout_starts_as_the_default_then_saves_and_resets(c):
    v = (await c.get(f"{BID}/overview/layout")).json()
    assert v["saved"] is False and v["cards"][0] == {"key": "tiles", "width": "full"} and v["hidden"] == []
    body = {"cards": [{"key": "gates", "width": "full"}, {"key": "tiles", "width": "full"}], "hidden": ["contract"]}
    put = await c.put(f"{BID}/overview/layout", json=body)
    assert put.status_code == 200 and put.json()["saved"] is True and put.json()["hidden"] == ["contract"]
    got = (await c.get(f"{BID}/overview/layout")).json()
    assert got["cards"][:2] == body["cards"] and "contract" not in [x["key"] for x in got["cards"]]
    assert (await c.delete(f"{BID}/overview/layout")).json()["saved"] is False
    assert (await c.get(f"{BID}/overview/layout")).json()["saved"] is False


@pytest.mark.parametrize("body", [
    {"cards": [{"key": "nope", "width": "half"}]},
    {"cards": [{"key": "buyer", "width": "half"}], "hidden": ["buyer"]},
    {"cards": [{"key": "buyer", "width": "wide"}]},
    {"cards": [], "extra": 1},
])
async def test_a_bad_overview_layout_is_refused(c, body):
    r = await c.put(f"{BID}/overview/layout", json=body)
    assert r.status_code in (400, 422), r.text
    assert (await c.get(f"{BID}/overview/layout")).json()["saved"] is False
