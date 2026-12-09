"""Picks that clash handed to the chat (DECISIONS 7.38): what the chat POST checks before it streams, the note the model is given, and that
nothing is written. A scripted model; the golden bid's key conflict ("Which value stands?": two values that clash, and "Ask the buyer")."""

import asyncio
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest
from apikit import client, create_app, make_services, settings_for
from apikit_facts import events_of
from chatkit import ScriptedChat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat import ChatStore  # noqa: E402
from fact_extractor.chat.ask import ConflictChoice, conflict_clash  # noqa: E402
from fact_extractor.ledger import BadRequest  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

BASE = "/api/bids/durham"


@pytest.fixture
async def setup(tmp_path):
    root = load.new_runs_copy(tmp_path)
    bid = Bid(Layout(root), "durham")
    build(bid)
    model = ScriptedChat(["Which do you want?"])
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=model))
    async with client(app) as c:
        [k] = [x for x in (await c.get(f"{BASE}/conflicts")).json() if x["origin"] == "key"]
        yield c, k, model, bid


def body(k, options, **more):
    return {"message": "I picked two", "conflict_choice": {"conflict_id": k["id"], "options": options, **more}}


async def test_clashing_picks_reach_the_model_as_a_note_and_nothing_is_written(setup):
    c, k, model, bid = setup
    before = (await c.get(f"{BASE}/changes")).json()
    r = await c.post(f"{BASE}/chat", json=body(k, [0, 1], text="the later one"))
    assert r.status_code == 200, r.text
    assert events_of(r.text)[-1]["message"]["text"] == "Which do you want?"
    note = model.seen[0][-1]
    assert note["role"] == "system" and model.seen[0][-2] == {"role": "user", "content": "I picked two"}
    first, second = k["options"][0]["label"], k["options"][1]["label"]
    assert f'"{k["title"]}" ({k["id"]})' in note["content"] and f"{first} and {second} (Both change the same fact or value, in different ways.)" in note["content"]
    assert f"Picked: {first}; {second}." in note["content"] and 'Their own words: "the later one"' in note["content"]
    assert "ask the customer what they want to do next" in note["content"]
    assert (await c.get(f"{BASE}/changes")).json() == before  # nothing recorded
    [one] = [x for x in (await c.get(f"{BASE}/conflicts")).json() if x["id"] == k["id"]]
    assert one["status"] == "open" and one["resolution"] is None and one["asked"] is None
    store = ChatStore(bid)
    logged = [e for e in store.events(store.sessions()[0]["session_id"]) if e["event"] == "conflict_choice"]
    assert [(e["conflict_id"], e["options"]) for e in logged] == [(k["id"], [0, 1])]


async def test_picks_that_are_not_allowed_are_400_with_why_and_nothing_is_said(setup):
    c, k, model, _bid = setup
    ask = k["exclusive"][0]

    async def refused(payload):
        r = await c.post(f"{BASE}/chat", json=payload)
        assert r.status_code == 400
        return r.json()["detail"]

    assert await refused(body(k, [0, 1])| {"conflict_choice": {"conflict_id": "k:nope", "options": [0, 1]}}) == "no conflict k:nope"
    assert await refused(body(k, [0])) == "conflict_choice needs at least two options that clash"
    assert await refused(body(k, [])) == "conflict_choice needs at least two options that clash"
    assert await refused(body(k, [0, 99])) == f"option must be between 0 and {len(k['options']) - 1}"
    assert await refused(body(k, [0, 0])) == "an option was given twice"
    assert await refused(body(k, [0, ask])) == f'"{k["options"][ask]["label"]}" stands alone: send it without the other options'
    both = body(k, [0, 1]) | {"choice": {"ask_id": "a_1", "option": "f_d1"}}
    assert await refused(both) == "send choice or conflict_choice, not both"
    assert (await c.get(f"{BASE}/chat")).json() == [] and model.chat_calls == []


async def test_an_answered_conflict_is_refused(setup):
    c, k, model, _bid = setup
    answered = (await c.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [0]})).json()
    for _ in range(200):  # the answer's own run (a pick with changes) uses the scripted model: let it end first
        run = (await c.get(f"{BASE}/conflicts")).json()[0]["run"]
        if answered["run"] is None or (run and run["status"] not in ("queued", "running")):
            break
        await asyncio.sleep(0.01)
    calls = len(model.chat_calls)
    r = await c.post(f"{BASE}/chat", json=body(k, [0, 1]))
    assert r.status_code == 400 and r.json()["detail"] == f"conflict {k['id']} is already resolved: reopen it to answer it again"
    assert len(model.chat_calls) == calls


def test_picks_that_do_not_clash_are_answered_not_talked_over():
    opts = [{"label": "Use A", "question": False, "changes": [{"op": "delete", "fact_id": "f_1"}]},
            {"label": "Use B", "question": False, "changes": [{"op": "delete", "fact_id": "f_2"}]}]
    state = SimpleNamespace(conflict=lambda cid: {"id": cid, "status": "open", "kind": "document", "title": "t", "options": opts})
    with pytest.raises(BadRequest, match="these options do not clash: answer the conflict with them instead"):
        conflict_clash(state, ConflictChoice("d:1", (0, 1), None))
