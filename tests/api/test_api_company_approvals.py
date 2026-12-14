"""`GET /api/company/approvals`: the open company-rule conflicts waiting for one role, across every bid."""

from apikit import client, create_app, make_services, settings_for
from rulekit import add_rules, bid_with_cards

from fact_extractor.store import Layout


def app_of(tmp_path):
    layout = Layout(tmp_path)
    book = add_rules(layout)
    bid_with_cards(layout, "alpha")
    bid_with_cards(layout, "beta", only=("r1",))
    return create_app(settings_for(tmp_path), make_services(tmp_path)), book


async def waiting(c, role):
    r = await c.get("/api/company/approvals", params={"role": role})
    assert r.status_code == 200
    return r.json()


async def test_a_role_gets_its_open_conflicts_from_every_bid(tmp_path):
    app, _ = app_of(tmp_path)
    async with client(app) as c:
        got = await waiting(c, "VP of Sales")
        assert sorted((x["bid_id"], x["bid_name"]) for x in got) == [("alpha", "alpha"), ("beta", "beta")]
        first = next(x for x in got if x["bid_id"] == "alpha")["conflict"]
        assert first["origin"] == "policy" and first["status"] == "open" and first["rule"]["approver"] == "VP of Sales"
        assert first["options"][0]["label"] .startswith("Approved by VP of Sales")
        assert [(x["bid_id"], x["conflict"]["rule"]["id"]) for x in await waiting(c, "Legal Director")] == [("alpha", "r2")]


async def test_the_role_is_matched_in_any_letter_case(tmp_path):
    app, _ = app_of(tmp_path)
    async with client(app) as c:
        assert len(await waiting(c, "vp of  SALES")) == 2


async def test_no_role_an_unknown_role_and_a_rule_with_no_exceptions_give_nothing(tmp_path):
    app, _ = app_of(tmp_path)
    async with client(app) as c:
        assert await waiting(c, "") == [] and await waiting(c, "Finance") == []
        assert (await c.get("/api/company/approvals")).json() == []


async def test_an_answered_conflict_and_one_asked_of_the_buyer_leave_the_list(tmp_path):
    app, _ = app_of(tmp_path)
    async with client(app) as c:
        by_bid = {x["bid_id"]: x for x in await waiting(c, "VP of Sales")}
        alpha, beta = by_bid["alpha"], by_bid["beta"]
        r = await c.post(f"/api/bids/alpha/conflicts/{alpha['conflict']['id']}/answer", json={"options": [0], "acting_as": "VP of Sales"})
        assert r.status_code == 200
        assert [x["bid_id"] for x in await waiting(c, "VP of Sales")] == ["beta"]
        asked = await c.post(f"/api/bids/beta/conflicts/{beta['conflict']['id']}/answer", json={"options": [2]})
        assert asked.status_code == 200 and asked.json()["status"] == "open"
        assert await waiting(c, "VP of Sales") == []


async def test_a_conflict_keeps_the_approver_it_was_made_with_until_the_bid_is_checked_again(tmp_path):
    app, book = app_of(tmp_path)
    async with client(app) as c:
        assert len(await waiting(c, "Legal Director")) == 1
        r = book.view().rules[1]
        book.change(r.id, name=r.name, words=r.words, approver="CFO", no_exceptions=False, on=True)
        # the list follows the card, which shows the rule as it was checked (the Conflicts page offers "Check again")
        assert len(await waiting(c, "Legal Director")) == 1 and await waiting(c, "CFO") == []
