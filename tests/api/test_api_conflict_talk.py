"""A conflict talked over with the chat (DECISIONS 7.40): the suggestions on the conflict view, what the chat POST checks before it streams,
and the note the model is given. A scripted model; the golden bid's key conflict ("Which value stands?")."""

import sys
from pathlib import Path

import pytest
from apikit import client, create_app, make_services, settings_for
from apikit_facts import events_of
from chatkit import ScriptedChat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid import suggest  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat import ChatStore  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
from fact_extractor.ledger.brief import stored_suggestions  # noqa: E402
from fact_extractor.store import Layout, write_json  # noqa: E402

BASE = "/api/bids/durham"
MADE = [{"label": "Use the document's value", "why": "It is the buyer's own"}, {"label": "Use the call's value", "why": "It is newer"}]


@pytest.fixture
async def setup(tmp_path):
    root = load.new_runs_copy(tmp_path)
    bid = Bid(Layout(root), "durham")
    build(bid)
    model = ScriptedChat(["Done talking."])
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=model))
    async with client(app) as c:
        views = (await c.get(f"{BASE}/conflicts")).json()
        [k] = [x for x in views if x["origin"] == "key"]
        yield c, k, views, model, bid


def store_for(bid, view, suggestions=MADE, *, stale=False):
    made = suggest.brief_hash({k: view[k] for k in ("title", "description", "sources", "sides")})
    write_json(bid.paths.suggestions, {"conflicts": {view["id"]: {"hash": made + ("x" if stale else ""), "suggestions": suggestions}}})


def talk(k, message="why is this a conflict?", **more):
    return {"message": message, "conflict_talk": {"conflict_id": k["id"], **more}}


async def test_the_view_has_suggestions_only_while_they_fit_the_conflict(setup):
    c, k, views, _model, bid = setup
    assert k["suggestions"] == [] and all(v["suggestions"] == [] for v in views)
    store_for(bid, k)
    shown = {v["id"]: v for v in (await c.get(f"{BASE}/conflicts")).json()}
    assert shown[k["id"]]["suggestions"] == MADE and sum(bool(v["suggestions"]) for v in shown.values()) == 1
    store_for(bid, k, stale=True)
    assert next(v for v in (await c.get(f"{BASE}/conflicts")).json() if v["id"] == k["id"])["suggestions"] == []


async def test_a_company_rule_conflict_never_shows_suggestions(setup):
    c, k, _views, _model, bid = setup
    store_for(bid, k)
    assert stored_suggestions(Ledger(bid), {**{x: k[x] for x in ("title", "description", "sources", "sides")}, "id": k["id"], "origin": "policy"}) == []


async def test_a_talk_reaches_the_model_with_the_conflict_in_full_and_the_suggestion_clicked(setup):
    c, k, _views, model, bid = setup
    store_for(bid, k)
    r = await c.post(f"{BASE}/chat", json=talk(k, MADE[1]["label"], suggestion=1))
    assert r.status_code == 200, r.text
    assert events_of(r.text)[-1]["message"]["text"] == "Done talking."
    note = model.seen[0][-1]
    assert note["role"] == "system" and model.seen[0][-2] == {"role": "user", "content": MADE[1]["label"]}
    body = note["content"]
    assert f'"{k["title"]}" ({k["id"]})' in body and "They clicked the suggested answer 2" in body and f'"{MADE[1]["label"]}"' in body
    assert all(s["text"] in " ".join(body.split()) and s["doc_label"] in body for s in k["sources"])
    assert all(f"{n}: {o['label']}" in body for n, o in enumerate(k["options"]))
    assert f"1. {MADE[0]['label']} (why: {MADE[0]['why']})" in body and "Never resolve the conflict on a question" in body
    store = ChatStore(bid)
    logged = [e for e in store.events(store.sessions()[0]["session_id"]) if e["event"] == "conflict_talk"]
    assert [(e["conflict_id"], e["suggestion"]) for e in logged] == [(k["id"], 1)]
    [one] = [x for x in (await c.get(f"{BASE}/conflicts")).json() if x["id"] == k["id"]]
    assert one["status"] == "open" and one["resolution"] is None


async def test_the_note_names_the_conflict_as_the_subject_and_comes_after_what_is_on_screen(setup):
    c, k, _views, model, bid = setup
    store_for(bid, k)
    r = await c.post(f"{BASE}/chat", json=talk(k, MADE[0]["label"], suggestion=0))
    assert r.status_code == 200, r.text
    seen = model.seen[0]
    body = " ".join(seen[-1]["content"].split())
    assert seen[-1]["role"] == "system" and seen[-2] == {"role": "user", "content": MADE[0]["label"]}
    assert f'This message is about the conflict "{k["title"]}" ({k["id"]}). It is not about the outline' in body
    assert "it is their decision and nothing about what they meant needs guessing" in body
    assert "resolve_conflict with dismissed true" in body and "Never resolve the conflict on a question" in body


async def test_own_words_without_a_suggestion_are_a_talk_too(setup):
    c, k, _views, model, _bid = setup
    r = await c.post(f"{BASE}/chat", json=talk(k, "I think the call is wrong"))
    assert r.status_code == 200, r.text
    assert "They clicked" not in model.seen[0][-1]["content"] and "(none)" in model.seen[0][-1]["content"]


async def test_a_talk_that_is_not_allowed_is_400_with_why_and_nothing_is_said(setup):
    c, k, _views, model, bid = setup

    async def refused(payload):
        r = await c.post(f"{BASE}/chat", json=payload)
        assert r.status_code == 400
        return r.json()["detail"]

    assert await refused({"message": "x", "conflict_talk": {"conflict_id": "k:nope"}}) == "no conflict k:nope"
    assert await refused(talk(k, suggestion=0)) == "the conflict has no suggestions"
    store_for(bid, k)
    assert await refused(talk(k, suggestion=2)) == "suggestion must be between 0 and 1"
    assert await refused(talk(k, suggestion=-1)) == "suggestion must be between 0 and 1"
    both = talk(k) | {"conflict_choice": {"conflict_id": k["id"], "options": [0, 1]}}
    assert await refused(both) == "send conflict_choice or conflict_talk, not both"
    assert await refused(talk(k) | {"choice": {"ask_id": "a_1", "option": "f_d1"}}) == "send choice or conflict_talk, not both"
    assert (await c.get(f"{BASE}/chat")).json() == [] and model.chat_calls == []
    answered = (await c.post(f"{BASE}/conflicts/{k['id']}/answer", json={"options": [0]})).json()
    assert answered["status"] == "resolved"
    assert await refused(talk(k)) == f"conflict {k['id']} is not open: reopen it to talk about it"
