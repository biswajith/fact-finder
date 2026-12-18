"""`GET /api/company/rules/{id}/cards`: every conflict card of one company rule, across every bid, whatever its state."""

from apikit import client, create_app, make_services, settings_for
from rulekit import add_rules, bid_with_cards

from fact_extractor.store import Layout


def app_of(tmp_path):
    layout = Layout(tmp_path)
    add_rules(layout)
    bid_with_cards(layout, "alpha")
    bid_with_cards(layout, "beta", only=("r1",))
    return create_app(settings_for(tmp_path), make_services(tmp_path))


async def cards(c, rule_id):
    r = await c.get(f"/api/company/rules/{rule_id}/cards")
    assert r.status_code == 200
    return r.json()


async def test_a_rule_gets_its_cards_from_every_bid_in_every_state(tmp_path):
    app = app_of(tmp_path)
    async with client(app) as c:
        got = await cards(c, "r1")
        assert [x["bid_id"] for x in got] == [b["bid_id"] for b in (await c.get("/api/bids")).json()]  # the bids' order
        assert [(x["bid_name"], x["conflict"]["status"]) for x in got] == [(x["bid_id"], "open") for x in got]
        assert all(x["conflict"]["rule"]["id"] == "r1" for x in got)
        by_bid = {x["bid_id"]: x["conflict"]["id"] for x in got}
        assert (await c.post(f"/api/bids/alpha/conflicts/{by_bid['alpha']}/answer", json={"options": [0], "acting_as": "VP of Sales"})).status_code == 200
        assert (await c.post(f"/api/bids/beta/conflicts/{by_bid['beta']}/answer", json={"options": [2]})).status_code == 200
        now = {x["bid_id"]: x["conflict"] for x in await cards(c, "r1")}
        assert (now["alpha"]["status"], bool(now["alpha"].get("asked"))) == ("resolved", False)
        assert now["alpha"]["resolution"]["label"].startswith("Approved by VP of Sales")
        assert (now["beta"]["status"], bool(now["beta"]["asked"])) == ("open", True)
        assert [x["bid_id"] for x in await cards(c, "r2")] == ["alpha"]


async def test_a_rule_with_no_cards_gives_an_empty_list(tmp_path):
    app = app_of(tmp_path)
    async with client(app) as c:
        assert await cards(c, "r4") == []


async def test_an_unknown_rule_is_a_404(tmp_path):
    app = app_of(tmp_path)
    async with client(app) as c:
        r = await c.get("/api/company/rules/r99/cards")
        assert r.status_code == 404 and "r99" in r.json()["detail"]
