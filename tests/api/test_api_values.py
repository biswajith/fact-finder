"""The values routes, on the Durham bid: one current value per key, its sources and the conflict between buyer sources."""

import sys
from pathlib import Path

import pytest
from apikit import client, create_app, make_services, settings_for

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

KEY = "meter-to-cash-module.users"
BASE = "/api/bids/durham"


@pytest.fixture
def durham(tmp_path):
    root = load.new_runs_copy(tmp_path)
    build(Bid(Layout(root), "durham"))
    return root


@pytest.fixture
async def dc(durham):
    async with client(create_app(settings_for(durham), make_services(durham))) as dc:
        yield dc


async def value(dc, key=KEY):
    return next(v for v in (await dc.get(f"{BASE}/values")).json()["values"] if v["key"] == key)


async def test_values_list_the_current_value_its_sources_and_its_conflict(dc):
    r = await dc.get(f"{BASE}/values")
    assert r.status_code == 200
    values = r.json()["values"]
    assert len(values) == 58 and [v["key"] for v in values] == sorted(v["key"] for v in values)
    v = await value(dc)
    assert (v["thing"], v["attribute"], v["status"], v["value"]) == ("Meter to cash module", "Users", "needs_review", "40")
    assert {"fact_id", "text", "doc_no", "doc_id", "level"} == set(v["sources"][0]) and v["sources"]
    assert [o["why"] for o in v["other"]] == ["open"] and v["other"][0]["value"] == "60 full users"
    assert v["conflict"]["origin"] == "key" and v["conflict"]["status"] == "open" and v["conflict"]["reason"] == f"key {KEY}"
    agreed = [x for x in values if x["status"] == "" and x["conflict"] is None]
    assert agreed and sum(x["conflict"] is not None for x in values) == 1  # only the buyer-against-buyer value has one


async def test_the_key_conflict_is_in_the_conflicts_too(dc):
    mine = [c for c in (await dc.get(f"{BASE}/conflicts")).json() if c["origin"] == "key"]
    assert [c["title"] for c in mine] == ["Two values for meter to cash module users: 40 or 60 full users"]
    assert [o["changes"][0]["op"] for o in mine[0]["options"][:2]] == ["set_value", "set_value"]


async def test_setting_a_value_settles_it_and_undo_takes_it_back(dc):
    r = await dc.put(f"{BASE}/values/{KEY}", json={"value": "50", "kind": "decision", "reason": "agreed on the call"})
    assert r.status_code == 200
    got = r.json()
    assert (got["value"], got["status"]) == ("50", "decided") and got["sources"] and got["entry_id"]
    assert got["conflict"]["status"] == "resolved" and got["conflict"]["resolution"]["label"] == "The value was set"
    feed = (await dc.get(f"{BASE}/changes")).json()
    assert feed[0]["op"] == "set_value" and feed[0]["description"] == "Set Meter to cash module: Users from 40 to 50"
    assert (await dc.post(f"{BASE}/changes/{got['entry_id']}/undo")).json() == {"ok": True}
    back = await value(dc)
    assert (back["value"], back["status"], back["conflict"]["status"]) == ("40", "needs_review", "open")


async def test_choosing_an_option_of_the_conflict_sets_the_value_and_reopening_takes_it_back(dc):
    cid = (await value(dc))["conflict"]["id"]
    done = await dc.post(f"{BASE}/conflicts/{cid}/answer", json={"options": [1]})
    assert done.status_code == 200 and done.json()["status"] == "resolved"
    v = await value(dc)
    assert (v["value"], v["status"]) == ("60 full users", "decided") and v["conflict"]["status"] == "resolved"
    assert (await dc.post(f"{BASE}/conflicts/{cid}/reopen")).json()["status"] == "open"
    v = await value(dc)
    assert (v["value"], v["status"], v["conflict"]["status"]) == ("40", "needs_review", "open")


async def test_the_same_value_changes_nothing_unless_it_settles_a_dispute(dc):
    agreed = next(x for x in (await dc.get(f"{BASE}/values")).json()["values"] if x["status"] == "")
    r = await dc.put(f"{BASE}/values/{agreed['key']}", json={"value": agreed["value"]})
    assert r.status_code == 200 and r.json()["unchanged"] is True
    assert [e for e in (await dc.get(f"{BASE}/changes")).json() if e["source"] != "document"] == []  # no edit; the documents' rows stay


async def test_set_value_refusals(dc):
    assert (await dc.put(f"{BASE}/values/no-such.key", json={"value": "x"})).status_code == 404
    bad = await dc.put(f"{BASE}/values/{KEY}", json={"value": " "})
    assert bad.status_code == 400 and "empty" in bad.json()["detail"]
    assert (await dc.put(f"{BASE}/values/{KEY}", json={"value": "5", "kind": "whim"})).status_code == 400
    assert (await dc.put(f"{BASE}/values/{KEY}", json={})).status_code == 400
    assert (await dc.put(f"{BASE}/values/{KEY}", json={"value": "5", "colour": "red"})).status_code == 400
    assert (await dc.put(f"{BASE}/values/nodot", json={"value": "5", "new": True})).status_code == 400  # a key is thing.attribute
    assert (await dc.put("/api/bids/nope/values/a.b", json={"value": "5"})).status_code == 404


async def test_a_new_key_may_be_set_when_asked(dc):
    r = await dc.put(f"{BASE}/values/site.parking", json={"value": "lot B", "new": True})
    assert r.status_code == 200 and (r.json()["value"], r.json()["status"], r.json()["sources"]) == ("lot B", "decided", [])
    assert (await value(dc, "site.parking"))["value"] == "lot B"
