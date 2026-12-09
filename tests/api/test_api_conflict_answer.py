"""The conflict view and the answer route on the golden Durham bid and on built conflicts: sources, questions, clashes, and
"Ask the buyer" kept open (DECISIONS 7.38, 7.39)."""

import sys
from pathlib import Path

import pytest
from apikit import client, create_app, make_services, settings_for

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

BASE = "/api/bids/durham"


@pytest.fixture
async def dc(tmp_path):
    root = load.new_runs_copy(tmp_path)
    build(Bid(Layout(root), "durham"))
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as dc:
        yield dc
    await app.state.services.summaries.wait_idle()


async def conflicts(dc):
    return (await dc.get(f"{BASE}/conflicts")).json()


async def test_every_conflict_has_a_question_sources_and_clashes(dc):
    got = await conflicts(dc)
    assert got
    for c in got:
        assert c["question"] and c["status"] in ("open", "resolved")
        assert [s["fact_id"] for s in c["sources"]] == [v["fact_id"] for v in c["voices"]] and c["sources"]
        assert all(s["doc_label"] and s["text"] for s in c["sources"])
        assert all(x["a"] < x["b"] and x["reason"] for x in c["clashes"])
        assert c["exclusive"] == [i for i, o in enumerate(c["options"]) if o["question"]]


async def test_the_key_conflict_asks_which_value_stands_and_ask_the_buyer_clashes_with_the_rest(dc):
    [k] = [c for c in await conflicts(dc) if c["origin"] == "key"]
    assert k["question"] == "Which value stands?" and k["exclusive"] == [len(k["options"]) - 1]
    ask = k["exclusive"][0]
    assert {(x["a"], x["b"]) for x in k["clashes"] if x["why"] == "ask"} == {(i, ask) for i in range(ask)}


async def test_ask_the_buyer_alone_keeps_it_open_and_others_with_it_are_a_400(dc):
    [k] = [c for c in await conflicts(dc) if c["origin"] == "key"]
    ask = k["exclusive"][0]
    r = await dc.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [0, ask]})
    assert r.status_code == 400 and r.json()["detail"] == '"Ask the buyer" stands alone: send it without the other options'
    done = (await dc.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [ask], "text": "waiting for the buyer"})).json()
    assert done["status"] == "open" and done["resolution"] is None and done["picks"] == [ask]
    assert done["asked"]["label"] == "Ask the buyer" and "waiting for the buyer" in done["asked"]["text"] and done["asked"]["at"]
    again = (await dc.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [0]})).json()  # a later answer closes it
    assert again["status"] == "resolved" and again["asked"] is None and again["picks"] == [0]


async def test_two_values_of_one_key_clash_with_a_409_naming_the_pair(dc):
    [k] = [c for c in await conflicts(dc) if c["origin"] == "key"]
    r = await dc.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [0, 1]})
    assert r.status_code == 409 and r.json()["clashes"] == [{"a": 0, "b": 1, "why": "same", "reason": "Both change the same fact or value, in different ways."}]
    assert not [e for e in (await dc.get(f"{BASE}/changes")).json() if e["op"] == "resolve"]  # nothing was written
