"""The company-rules check of a bid over the API: stale or not, checking again, the conflict it makes, and who answered."""

import json
import re
import sys
from pathlib import Path

import pytest
from apikit import ScriptedModels, client, create_app, make_services, settings_for
from conftest import ScriptedClient, task_name

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.company import RuleBook  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

BASE = f"/api/bids/{harbor.BID}"


def policy_model(req):
    """Says the statement that mentions a contract term breaks every rule."""
    if task_name(req) != "POLICY":
        return "END|0\n"
    n = next(m.group(1) for m in re.finditer(r"^S(\d+)\|.*contract term", req.task, re.M))
    return f"S{n}|C1|contracts of five years|contracts of two years\nEND|1\n"


def app_of(tmp_path, *, small="default"):
    harbor.install(tmp_path)
    build(Bid(Layout(tmp_path), harbor.BID))
    models = ScriptedModels(None, ScriptedClient(policy_model) if small == "default" else small)
    return create_app(settings_for(tmp_path), make_services(tmp_path, models=models)), RuleBook(Layout(tmp_path))


def add(book, **kw):
    return book.add(**{"name": "Contract length", "words": "Contracts run at most two years.", "approver": "CFO", "no_exceptions": False, **kw})


async def policy_conflicts(c):
    return [x for x in (await c.get(f"{BASE}/conflicts")).json() if x["origin"] == "policy"]


async def test_stale_is_false_with_no_rule_and_true_once_a_rule_is_on_and_not_checked(tmp_path):
    app, book = app_of(tmp_path)
    async with client(app) as c:
        assert (await c.get(f"{BASE}/policy")).json() == {"stale": False}
        add(book)
        assert (await c.get(f"{BASE}/policy")).json() == {"stale": True}


async def test_check_again_stores_the_answer_makes_the_card_and_clears_stale(tmp_path):
    app, book = app_of(tmp_path)
    rule = add(book)
    async with client(app) as c:
        r = await c.post(f"{BASE}/policy/check")
        assert r.status_code == 200
        [card] = [x for x in r.json() if x["origin"] == "policy"]
        assert card["rule"] == {"id": rule.id, "name": "Contract length", "words": rule.words, "approver": "CFO", "no_exceptions": False}
        assert card["question"] == "Do we accept this, beyond our company rule?" and card["exclusive"] == [2]
        assert (await c.get(f"{BASE}/policy")).json() == {"stale": False}
        assert json.loads(Bid(Layout(tmp_path), harbor.BID).paths.policy.read_text())["breaks"]
        book.change(rule.id, name="Contract length", words="Contracts run at most one year.", approver="CFO", no_exceptions=False, on=True)
        assert (await c.get(f"{BASE}/policy")).json() == {"stale": True}


async def test_with_no_model_key_check_again_is_refused_and_writes_nothing(tmp_path):
    app, book = app_of(tmp_path, small=None)
    add(book)
    async with client(app) as c:
        r = await c.post(f"{BASE}/policy/check")
    assert r.status_code == 400 and r.json()["detail"] == "No model key is set, so the company rules can't be checked"
    assert not Bid(Layout(tmp_path), harbor.BID).paths.policy.exists()


async def test_the_answer_keeps_who_it_was_given_as_and_both_picks_clash(tmp_path):
    app, book = app_of(tmp_path)
    add(book)
    async with client(app) as c:
        await c.post(f"{BASE}/policy/check")
        [card] = await policy_conflicts(c)
        both = await c.post(f"{BASE}/conflicts/{card['id']}/answer", json={"options": [0, 1]})
        assert both.status_code == 409
        r = await c.post(f"{BASE}/conflicts/{card['id']}/answer", json={"options": [0], "acting_as": "  VP of Sales "})
        done = r.json()
        assert done["status"] == "resolved" and done["resolution"]["label"].startswith("Approved by CFO")
        assert done["resolution"]["acting_as"] == "VP of Sales" and done["run"] is None
        assert (await policy_conflicts(c))[0]["resolution"]["acting_as"] == "VP of Sales"


@pytest.mark.parametrize("bad", ["x" * 81, 5])
async def test_acting_as_is_strict(tmp_path, bad):
    app, book = app_of(tmp_path)
    add(book)
    async with client(app) as c:
        await c.post(f"{BASE}/policy/check")
        [card] = await policy_conflicts(c)
        assert (await c.post(f"{BASE}/conflicts/{card['id']}/answer", json={"options": [0], "acting_as": bad})).status_code == 400


async def test_a_conflict_of_another_origin_has_no_rule_and_no_acting_as_unless_given(tmp_path):
    app, _ = app_of(tmp_path)
    async with client(app) as c:
        other = next(x for x in (await c.get(f"{BASE}/conflicts")).json() if x["origin"] != "policy")
        assert "rule" not in other
        done = (await c.post(f"{BASE}/conflicts/{other['id']}/answer", json={"options": [other["exclusive"][0]], "acting_as": "CFO"})).json()
        assert done["asked"]["acting_as"] == "CFO"
